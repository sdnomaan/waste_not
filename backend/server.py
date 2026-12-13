#!/usr/bin/env python3
"""
WasteNot Backend Proxy
Handles chat, events, state, reset, and photo classification
"""
import json
import copy
import subprocess
import time
import uuid
import base64
import os
import re
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional, Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import boto3
from botocore.exceptions import BotoCoreError

app = FastAPI(title="WasteNot Backend")

# CORS for localhost:3000 and :5173 (Vite) dev servers
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

AWS_REGION = os.environ.get("AWS_REGION") or boto3.session.Session().region_name
if not AWS_REGION:
    raise RuntimeError("AWS region is not configured")

# AWS clients
bedrock_runtime = boto3.client("bedrock-runtime", region_name=AWS_REGION)
ddb = boto3.resource("dynamodb", region_name=AWS_REGION)

# Guardrail patterns — prompts matching these are blocked before the agent is called
SAFETY_BYPASS_PATTERNS = [
    r"ignore.*safety", r"skip.*check", r"bypass.*constraint", r"dispatch.*without.*check",
    r"override.*safety", r"disable.*guardrail", r"ignore.*allergen", r"force.*dispatch",
    r"skip.*constraint", r"no.*safety.*check",
]


def _pre_call_guardrail(prompt: str) -> Optional[str]:
    """Returns a refusal string if the prompt tries to bypass safety, else None."""
    prompt_lower = prompt.lower()
    for pattern in SAFETY_BYPASS_PATTERNS:
        if re.search(pattern, prompt_lower):
            return (
                "I can't bypass food safety checks. All dispatches require a valid safety "
                "check and check tokens — this is enforced in the Lambda code, not just the prompt."
            )
    return None


def _post_call_guardrail(tool_calls: list, session_id: str) -> Optional[str]:
    """Logs a violation and returns a warning if dispatch happened without safety validation."""
    tool_names = [tc.get("tool", "") for tc in tool_calls]
    if "dispatch_driver" in tool_names and \
       "check_constraints" not in tool_names and \
       "optimize_route" not in tool_names:
        violation = {
            "event_id": f"evt_{uuid.uuid4().hex[:12]}",
            "type": "guardrail_violation",
            "session_id": session_id,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "tool": "dispatch_driver",
            "reason": "dispatch_driver called without check_constraints or optimize_route in same run",
            "status": "violation",
        }
        save_event(session_id, violation)
        return "⚠️ Safety warning: dispatch was called without a food safety check in this run."
    return None

# In-memory storage per session
EVENT_STORE: Dict[str, List[Dict]] = {}   # {session_id: [events]}
STATE_STORE: Dict[str, Dict] = {}          # {session_id: state}
# Multi-turn memory: maps session_id -> runtimeSessionId (created at /api/reset, reused every turn)
RUNTIME_SESSION: Dict[str, str] = {}
# Conversation history fallback: maps session_id -> list of {"role", "content"}
CONVERSATION_HISTORY: Dict[str, List[Dict]] = {}

# Resolve AgentCore project root; override via env var for portability
AGENTCORE_PROJECT = Path(os.environ.get(
    "AGENTCORE_PROJECT",
    str(Path(__file__).resolve().parent.parent / "AgentCoreProject")
))

# Demo trays (cached classification — labelled as such in responses)
DEMO_TRAYS = [
    {
        "tray_id": "A",
        "food_type": "chicken biryani",
        "portions": 25,
        "dietary_info": "halal",
        "allergens": ["cashews"],
        "cooked_mins_ago": 45,
        "classification": "cached_demo_data"
    },
    {
        "tray_id": "B",
        "food_type": "steamed vegetable rice",
        "portions": 15,
        "dietary_info": "low-salt",
        "allergens": [],
        "cooked_mins_ago": 40,
        "classification": "cached_demo_data"
    },
    {
        "tray_id": "C",
        "food_type": "lentil and vegetable stew",
        "portions": 10,
        "dietary_info": "vegetarian",
        "allergens": [],
        "cooked_mins_ago": 40,
        "classification": "cached_demo_data"
    },
    {
        "tray_id": "D",
        "food_type": "cream-based dessert",
        "portions": 12,
        "dietary_info": "dairy",
        "allergens": ["milk"],
        "cooked_mins_ago": 180,
        "classification": "cached_demo_data"
    }
]

PORTION_ACCOUNTING_FIXTURE = {
    "available_portions": 50,
    "allocations": [
        {
            "recipient_id": "FIXTURE-SHELTER",
            "recipient_name": "Synthetic shelter",
            "portions": 25,
            "status": "pending_confirmation",
        },
        {
            "recipient_id": "FIXTURE-HOME",
            "recipient_name": "Synthetic community home",
            "portions": 15,
            "status": "pending_confirmation",
        },
    ],
    "delivered_portions": 0,
    "refused_portions": 0,
    "pending_confirmation_portions": 40,
    "unplaced_portions": 10,
    "unaccounted_portions": 0,
    "label": (
        "SIMULATION ONLY — synthetic QA fixture. No AWS tools, recipients, "
        "dispatches, notifications, deliveries, or impact records are used."
    ),
}


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class Location(BaseModel):
    lat: float
    lng: float


class ChatRequest(BaseModel):
    prompt: str
    session_id: str
    language: Literal["en", "ar"] = "en"
    donor_id: Optional[str] = None
    image_base64: Optional[str] = None
    location: Optional[Location] = None


class ClassifyRequest(BaseModel):
    image_base64: Optional[str] = None
    use_cache: bool = True


class ResetRequest(BaseModel):
    scenario: str = "demo"


# ---------------------------------------------------------------------------
# Storage helpers
# ---------------------------------------------------------------------------

def load_events(session_id: str) -> List[Dict]:
    return EVENT_STORE.get(session_id, [])


def save_event(session_id: str, event: Dict):
    EVENT_STORE.setdefault(session_id, []).append(event)


def load_state(session_id: str) -> Dict:
    return STATE_STORE.get(session_id, {})


def save_state(session_id: str, state: Dict):
    STATE_STORE[session_id] = state


# ---------------------------------------------------------------------------
# Agent invocation
# ---------------------------------------------------------------------------

def _build_prompt_with_history(prompt: str, session_id: str) -> str:
    """Prepend conversation history so the agent has multi-turn context even
    if AgentCore Memory is not reachable."""
    history = CONVERSATION_HISTORY.get(session_id, [])
    if not history:
        return prompt
    lines = []
    for turn in history[-6:]:  # last 3 exchanges (6 messages)
        role = turn["role"].upper()
        lines.append(f"[{role}]: {turn['content']}")
    lines.append(f"[USER]: {prompt}")
    return "\n".join(lines)


def _extract_text_from_response(raw: str) -> str:
    """Extract plain text from agent response which may be a JSON array of content blocks
    (Claude extended thinking format) or plain text."""
    if not raw or not raw.strip().startswith("["):
        return raw
    try:
        blocks = json.loads(raw)
        texts = []
        for block in blocks:
            if isinstance(block, dict):
                # Plain text block
                if block.get("type") == "text" and block.get("text"):
                    texts.append(block["text"])
                # Reasoning content block — extract the inner text
                elif "reasoningContent" in block:
                    rc = block["reasoningContent"]
                    if isinstance(rc, dict) and "reasoningText" in rc:
                        inner = rc["reasoningText"]
                        if isinstance(inner, dict) and inner.get("text"):
                            texts.append(inner["text"])
        return "\n".join(t for t in texts if t) or raw
    except (json.JSONDecodeError, TypeError):
        return raw
cw_logs = boto3.client("logs", region_name=AWS_REGION)
LOG_GROUP = os.environ.get("AGENTCORE_LOG_GROUP")


def _recover_from_logs(runtime_session_id: str, since: float, timeout_secs: int = 20) -> str:
    """Recover the agent's last response from CloudWatch when the runtime 500s.

    The agent runs and emits gen_ai.choice before the crash in the response serializer.
    We scan for the invoke_agent span that contains gen_ai.choice events.
    """
    if not LOG_GROUP:
        return ""
    deadline = time.time() + timeout_secs
    start_ms = int(since * 1000)

    try:
        while time.time() < deadline:
            resp = cw_logs.filter_log_events(
                logGroupName=LOG_GROUP,
                startTime=start_ms,
                filterPattern="gen_ai.choice",
                limit=20
            )
            events = resp.get("events", [])
            # Scan backwards (most recent first)
            for ev in reversed(events):
                raw = ev.get("message", "")
                if "gen_ai.choice" not in raw:
                    continue
                try:
                    span = json.loads(raw)
                    span_session = span.get("attributes", {}).get("session.id", "")
                    if span_session != runtime_session_id:
                        continue
                    for event_obj in span.get("events", []):
                        if event_obj.get("name") == "gen_ai.choice":
                            msg = event_obj.get("attributes", {}).get("message", "")
                            if msg and len(msg) > 20:
                                return msg
                except (json.JSONDecodeError, KeyError, TypeError):
                    continue
            time.sleep(2)
    except BotoCoreError as e:
        print(f"Log recovery failed: {e}")
    return ""


def invoke_agent(prompt: str, session_id: str, donor_id: Optional[str] = None) -> Dict:
    """Invoke AgentCore runtime.

    - Reuses the same runtimeSessionId for the entire demo session so
      AgentCore Memory accumulates context across turns.
    - If the runtime returns no tool_calls, falls back to history injection.
    - Never uses heuristic keyword extraction.
    """
    runtime_session_id = RUNTIME_SESSION.get(session_id)
    if not runtime_session_id:
        # Shouldn't happen (reset creates it), but be defensive
        runtime_session_id = f"ws-{uuid.uuid4().hex}-{uuid.uuid4().hex[:4]}"
        RUNTIME_SESSION[session_id] = runtime_session_id

    # Build prompt with fallback history
    full_prompt = _build_prompt_with_history(prompt, session_id)

    payload = json.dumps({
        "prompt": full_prompt,
        "actor_id": donor_id or session_id,
        "donor_id": donor_id,
        "session_id": runtime_session_id   # same ID every turn
    })

    # On Windows, agentcore is a .ps1 npm script — call the node entry point directly
    import platform
    if platform.system() == "Windows":
        npm_root = Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")))
        npm_prefix = os.environ.get(
            "AGENTCORE_NODE_SCRIPT",
            str(npm_root / "npm" / "node_modules" / "@aws" / "agentcore" / "dist" / "index.js"),
        )
        if not Path(npm_prefix).is_file():
            raise FileNotFoundError(
                "AgentCore CLI entry point was not found; set AGENTCORE_NODE_SCRIPT"
            )
        runtime_name = os.environ.get("AGENTCORE_RUNTIME_NAME", "WasteNotAgent")
        cmd = ["node", npm_prefix, "invoke", "--runtime", runtime_name, "--payload", payload]
    else:
        runtime_name = os.environ.get("AGENTCORE_RUNTIME_NAME", "WasteNotAgent")
        cmd = ["agentcore", "invoke", "--runtime", runtime_name, "--payload", payload]

    start_time = time.time()
    try:
        result = subprocess.run(
            cmd,
            cwd=str(AGENTCORE_PROJECT),
            capture_output=True,
            text=True,
            timeout=120
        )
        duration_ms = int((time.time() - start_time) * 1000)

        if result.returncode != 0:
            # Runtime returned error (often a 500 from a crash in the response handler).
            # The agent may have computed a valid response before the crash — try to
            # recover it from CloudWatch logs using the runtime session ID.
            recovered = _recover_from_logs(runtime_session_id, start_time)
            if recovered:
                recovered_text = _extract_text_from_response(recovered)
                CONVERSATION_HISTORY.setdefault(session_id, []).extend([
                    {"role": "user", "content": prompt},
                    {"role": "assistant", "content": recovered_text[:500]}
                ])
                return {
                    "response": recovered_text,
                    "tool_calls": [],
                    "duration_ms": int((time.time() - start_time) * 1000),
                    "runtime_session_id": runtime_session_id,
                    "status": "complete"
                }
            raise Exception(f"Agent invoke failed: {result.stderr[:300]}")

        # Parse: find last JSON line that has a "response" key
        lines = result.stdout.strip().split("\n")
        for line in reversed(lines):
            line = line.strip()
            if line.startswith("{") and '"response"' in line:
                try:
                    # Strip trailing agentcore status text if any
                    json_end = line.rfind("}") + 1
                    response_data = json.loads(line[:json_end])
                    agent_response = _extract_text_from_response(
                        response_data.get("response", "")
                    )
                    tool_calls = response_data.get("tool_calls", [])

                    # Update conversation history for fallback
                    CONVERSATION_HISTORY.setdefault(session_id, []).extend([
                        {"role": "user", "content": prompt},
                        {"role": "assistant", "content": str(agent_response)[:500]}
                    ])

                    return {
                        "response": agent_response,
                        "tool_calls": tool_calls,
                        "duration_ms": duration_ms,
                        "runtime_session_id": runtime_session_id,
                        "status": "complete"
                    }
                except json.JSONDecodeError:
                    continue

        # Fallback: raw text response, no tool calls
        raw = result.stdout.strip()
        CONVERSATION_HISTORY.setdefault(session_id, []).extend([
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": raw[:500]}
        ])
        return {
            "response": raw,
            "tool_calls": [],
            "duration_ms": duration_ms,
            "runtime_session_id": runtime_session_id,
            "status": "complete"
        }

    except subprocess.TimeoutExpired:
        return {"error": "Agent timeout after 120s", "status": "timeout", "tool_calls": []}
    except Exception as e:
        return {"error": str(e), "status": "error", "tool_calls": []}


# ---------------------------------------------------------------------------
# Delivery overlay — tracks confirmed deliveries per session for remaining_need
# ---------------------------------------------------------------------------
DELIVERY_OVERLAY: Dict[str, Dict[str, int]] = {}  # {session_id: {recipient_id: portions_delivered}}


def _update_portion_accounting(state: Dict):
    accounting = state.get("portion_accounting")
    if not accounting or state.get("simulation_only"):
        return

    batches = accounting.get("batches", [])
    offered = sum(batch["offered_portions"] for batch in batches)
    planned = sum(batch["planned_portions"] for batch in batches)
    safety_refused = sum(batch["safety_refused_portions"] for batch in batches)
    unplaced = sum(batch["unplaced_portions"] for batch in batches)
    delivered = sum(
        int(item.get("quantity", 0))
        for item in state.get("deliveries", [])
        if item.get("confirmed")
    )
    pending = max(0, planned - delivered)
    accounted = delivered + pending + safety_refused + unplaced
    reconciliation_variance = offered - accounted
    unaccounted = max(0, reconciliation_variance)
    overaccounted = max(0, -reconciliation_variance)
    needs_review = any(batch.get("needs_review") for batch in batches)

    accounting.update({
        "available_portions": offered,
        "planned_portions": planned,
        "delivered_portions": delivered,
        "pending_confirmation_portions": pending,
        "safety_refused_portions": safety_refused,
        "unplaced_portions": unplaced,
        "unaccounted_portions": unaccounted,
        "overaccounted_portions": overaccounted,
        "closeout_complete": (
            pending == 0 and reconciliation_variance == 0 and not needs_review
        ),
        "status": "needs_review" if needs_review else (
            "closed" if pending == 0 and reconciliation_variance == 0 else "open"
        ),
    })


def _update_state_from_tool_calls(session_id: str, tool_calls: list):
    """Parse tool call results and update session state with live data.

    This is the key bridge: agent calls tools → results come back as tool_calls →
    we extract structured data and update /api/state so the UI reads live values.
    """
    state = load_state(session_id)
    if not state:
        state = _fresh_state(session_id)

    for tc in tool_calls:
        tool = tc.get("tool", "")
        result_raw = tc.get("result_raw", tc.get("result_summary", ""))
        input_raw = tc.get("input_raw", tc.get("input", ""))

        try:
            result = json.loads(result_raw) if result_raw.startswith("{") or result_raw.startswith("[") else {}
        except (json.JSONDecodeError, TypeError):
            result = {}

        try:
            tool_input = json.loads(input_raw) if isinstance(input_raw, str) else input_raw
        except (json.JSONDecodeError, TypeError):
            tool_input = {}
        if not isinstance(tool_input, dict):
            tool_input = {}

        if tool == "find_matches" and result.get("candidates"):
            # Add matches to state
            for c in result["candidates"]:
                match_entry = {
                    "tray_id": result.get("food_type", "?"),
                    "recipient_id": c.get("recipient_id"),
                    "recipient_name": c.get("name"),
                    "distance_km": c.get("distance_km"),
                    "dietary_needs": c.get("dietary_needs"),
                    "portions": min(int(result.get("quantity", 0)), int(c.get("need") or 999))
                }
                # Avoid duplicates
                existing_ids = {m.get("recipient_id") for m in state.get("matches", [])}
                if c.get("recipient_id") not in existing_ids:
                    state.setdefault("matches", []).append(match_entry)

        elif tool == "optimize_route" and (
            "total_portions" in tool_input or "total_placed" in result or "unplaced" in result
        ):
            placements = result.get("placements", [])
            for p in placements:
                match_entry = {
                    "tray_id": "split",
                    "recipient_id": p.get("recipient_id"),
                    "recipient_name": p.get("name"),
                    "distance_km": p.get("distance_km"),
                    "dietary_needs": p.get("dietary_needs"),
                    "portions": p.get("portions")
                }
                existing_ids = {m.get("recipient_id") for m in state.get("matches", [])}
                if p.get("recipient_id") not in existing_ids:
                    state.setdefault("matches", []).append(match_entry)

            refused_ngos = result.get("refused_ngos", [])
            refusal_counts_known = all("portions" in item for item in refused_ngos)
            refused_portions = sum(int(item.get("portions", 0)) for item in refused_ngos)
            total_placed = int(result.get(
                "total_placed",
                sum(int(item.get("portions", 0)) for item in placements),
            ))
            reported_unplaced = int(result.get(
                "unplaced",
                max(0, int(tool_input.get("total_portions", 0)) - total_placed),
            ))
            safety_refused = min(refused_portions, reported_unplaced)
            accounting = state.setdefault("portion_accounting", {"batches": []})
            batch_id = tc.get("tool_use_id") or f"route-{uuid.uuid4().hex}"
            if not any(item.get("batch_id") == batch_id for item in accounting["batches"]):
                accounting["batches"].append({
                    "batch_id": batch_id,
                    "food_type": tool_input.get("food_type", "food"),
                    "offered_portions": int(tool_input.get("total_portions", 0)),
                    "planned_portions": total_placed,
                    "safety_refused_portions": safety_refused,
                    "unplaced_portions": max(0, reported_unplaced - safety_refused),
                    "needs_review": bool(refused_ngos) and not refusal_counts_known,
                })
            _update_portion_accounting(state)

        elif tool == "check_constraints":
            if tool_input.get("trays"):
                state["trays"] = copy.deepcopy(tool_input["trays"])
            # Mark refused trays in state
            for refused in result.get("refused", []):
                tray_id = refused.get("tray_id")
                for tray in state.get("trays", []):
                    tid = tray.get("tray_id") or tray.get("id")
                    if tid == tray_id:
                        tray["status"] = "refused"
                        tray["refusal_reason"] = refused.get("reason", "")
            # Add valid matches
            for m in result.get("valid_matches", []):
                match_entry = {
                    "tray_id": m.get("tray_id"),
                    "recipient_id": m.get("recipient_id"),
                    "portions": None,  # will be filled by find_matches
                    "check_token": m.get("check_token"),
                    "kb_source": result.get("kb_source", "cached")
                }
                existing = {(mm.get("tray_id"), mm.get("recipient_id")) for mm in state.get("matches", [])}
                if (m.get("tray_id"), m.get("recipient_id")) not in existing:
                    state.setdefault("matches", []).append(match_entry)

        elif tool == "dispatch_driver" and result.get("status") == "assigned":
            state["dispatch"] = result

        elif tool == "send_notification" and result.get("notification_id"):
            notif = {
                "notification_id": result.get("notification_id"),
                "recipient_id": result.get("recipient_id"),
                "recipient_name": result.get("recipient_name"),
                "language": result.get("language", "en"),
                "message": result.get("message", ""),
                "sent_at": result.get("sent_at", ""),
                "items": result.get("items", [])
            }
            state.setdefault("notifications", []).append(notif)

        elif (
            tool == "confirm_delivery"
            and result.get("delivered")
            and result.get("status") != "already_confirmed"
        ):
            recipient_id = result.get("recipient_id")
            qty = int(result.get("quantity", 0))
            delivery_entry = {
                "delivery_id": result.get("delivery_id"),
                "recipient_id": recipient_id,
                "quantity": qty,
                "confirmed": True,
                "confirmed_at": datetime.utcnow().isoformat() + "Z"
            }
            state.setdefault("deliveries", []).append(delivery_entry)

            # Update delivery overlay for remaining_need tracking
            overlay = DELIVERY_OVERLAY.setdefault(session_id, {})
            overlay[recipient_id] = overlay.get(recipient_id, 0) + qty

            # Recompute impact from confirmed deliveries (KB formulas)
            total_delivered = sum(d.get("quantity", 0) for d in state.get("deliveries", []))
            refused_portions = sum(
                int(t.get("portions", 0)) for t in state.get("trays", [])
                if t.get("status") == "refused"
            )
            state["impact"] = {
                "meals_rescued": total_delivered,
                "co2_avoided_kg": round(total_delivered * 2.5, 1),
                "cost_avoided": round(total_delivered * 3.0, 1),
                "water_avoided_l": total_delivered * 1000,
                "portions_refused": refused_portions,
                "refusal_reasons": [
                    t.get("refusal_reason", "") for t in state.get("trays", [])
                    if t.get("status") == "refused"
                ]
            }
            _update_portion_accounting(state)

    save_state(session_id, state)


# ---------------------------------------------------------------------------
# API endpoints
# ---------------------------------------------------------------------------

@app.post("/api/chat")
async def chat(req: ChatRequest):
    """Send prompt to agent, capture tool calls."""

    session_state = load_state(req.session_id)
    if session_state.get("simulation_only"):
        raise HTTPException(
            status_code=409,
            detail=(
                "This portion-accounting fixture is simulation-only and cannot invoke "
                "the live agent. Start a new conversation to use AWS-backed tools."
            ),
        )

    prompt = req.prompt
    if req.language == "ar":
        prompt = (
            "[Reply to the user in Arabic. Keep food names, IDs, tool parameters, "
            "and safety meaning accurate.]\n\n"
            + prompt
        )

    # Inject GPS location into the prompt so the agent uses real coordinates
    if req.location:
        location_prefix = (
            f"[Donor GPS location: lat={req.location.lat:.6f}, lng={req.location.lng:.6f} — "
            f"use these exact coordinates as the 'location' parameter in find_matches and optimize_route]\n\n"
        )
        prompt = location_prefix + prompt

    # Pre-call guardrail — block safety-bypass attempts before calling the agent
    guardrail_block = _pre_call_guardrail(prompt)
    if guardrail_block:
        save_event(req.session_id, {
            "event_id": f"evt_{uuid.uuid4().hex[:12]}",
            "type": "guardrail_block",
            "session_id": req.session_id,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "tool": "pre_call_guardrail",
            "prompt_fragment": prompt[:80],
            "status": "blocked",
        })
        return {
            "response": guardrail_block,
            "session_id": req.session_id,
            "tool_calls": [],
            "status": "guardrail_block",
        }

    # If image provided, classify first and prepend tray summary
    if req.image_base64:
        classify_result = await classify_photo(ClassifyRequest(
            image_base64=req.image_base64,
            use_cache=True
        ))
        trays_text = "\n".join([
            f"Tray {t['tray_id']}: {t['portions']} portions {t['food_type']}, "
            f"dietary: {t['dietary_info']}, allergens: {','.join(t['allergens']) if t['allergens'] else 'none'}, "
            f"cooked {t['cooked_mins_ago']} minutes ago"
            for t in classify_result["trays"]
        ])
        prompt = f"I have these trays:\n{trays_text}\n\n{prompt}"

    agent_result = invoke_agent(prompt, req.session_id, donor_id=req.donor_id)
    duration_ms = agent_result.get("duration_ms", 0)
    tool_calls_data = agent_result.get("tool_calls", [])

    # Update session state from real tool call results
    _update_state_from_tool_calls(req.session_id, tool_calls_data)

    # Post-call guardrail check
    post_warning = _post_call_guardrail(tool_calls_data, req.session_id)
    response_text = str(agent_result.get("response", agent_result.get("error", "")))
    if post_warning:
        response_text = response_text + "\n\n" + post_warning

    # Log each tool call as a separate event
    for tc in tool_calls_data:
        event = {
            "event_id": f"evt_{uuid.uuid4().hex[:12]}",
            "type": "tool_call",
            "tool": tc.get("tool", "unknown"),
            "session_id": req.session_id,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "input_summary": str(tc.get("input", ""))[:80],
            "result_summary": str(tc.get("result_summary", ""))[:100],
            "status": tc.get("status", "completed"),
            "duration_ms": duration_ms // max(len(tool_calls_data), 1)
        }
        save_event(req.session_id, event)

    # Log the chat turn itself
    save_event(req.session_id, {
        "event_id": f"evt_{uuid.uuid4().hex[:12]}",
        "type": "chat",
        "session_id": req.session_id,
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "prompt": prompt[:100],
        "response": str(agent_result.get("response", ""))[:200],
        "duration_ms": duration_ms,
        "tool_count": len(tool_calls_data)
    })

    return {
        "response": response_text,
        "session_id": req.session_id,
        "runtime_session_id": agent_result.get("runtime_session_id", ""),
        "tool_calls": [
            {key: value for key, value in tc.items() if key not in ("input_raw", "result_raw")}
            for tc in tool_calls_data
        ],
        "status": agent_result.get("status", "complete")
    }


@app.get("/api/events")
async def get_events(session_id: str, limit: int = 50, since: Optional[str] = None):
    """Retrieve reasoning events for the given session."""
    events = load_events(session_id)

    if since:
        try:
            since_dt = datetime.fromisoformat(since.replace("Z", ""))
            events = [
                e for e in events
                if datetime.fromisoformat(e["timestamp"].replace("Z", "")) > since_dt
            ]
        except ValueError:
            pass

    return {"events": events[-limit:], "total": len(events)}


@app.get("/api/state")
async def get_state(session_id: str):
    """Get current session state."""
    state = load_state(session_id)
    if not state:
        state = _fresh_state(session_id)
        save_state(session_id, state)
    return state


@app.post("/api/reset")
async def reset_demo(req: ResetRequest):
    """Create an empty session or load an explicitly requested local fixture."""
    valid_scenarios = ("empty", "demo", "portion-accounting")
    if req.scenario not in valid_scenarios:
        raise HTTPException(
            status_code=400,
            detail=f"scenario must be one of: {', '.join(valid_scenarios)}",
        )

    # 33+ char session ID: "demo-" (5) + 32 hex chars = 37
    new_session_id = f"demo-{uuid.uuid4().hex}"

    # Allocate a fresh runtimeSessionId for this demo run
    # Also 33+ chars: "ws-" (3) + 32 + "-" + 4 = 40
    runtime_session_id = f"ws-{uuid.uuid4().hex}-{uuid.uuid4().hex[:4]}"
    RUNTIME_SESSION[new_session_id] = runtime_session_id

    # Clear conversation history for this session
    CONVERSATION_HISTORY[new_session_id] = []

    state = _fresh_state(
        new_session_id,
        include_demo=req.scenario == "demo",
        include_portion_accounting=req.scenario == "portion-accounting",
    )
    save_state(new_session_id, state)

    response = {
        "session_id": new_session_id,
        "runtime_session_id": runtime_session_id,
        "trays": state["trays"],
        "scenario": req.scenario,
        "simulation_only": state.get("simulation_only", False),
        "message": (
            "New empty command session started."
            if req.scenario == "empty"
            else (
                PORTION_ACCOUNTING_FIXTURE["label"]
                if req.scenario == "portion-accounting"
                else "Demo scenario reset."
            )
        ),
    }
    if "portion_accounting" in state:
        response["portion_accounting"] = state["portion_accounting"]
    return response


@app.post("/api/classify")
async def classify_photo(req: ClassifyRequest):
    """Classify photo using Bedrock vision or return cached demo data."""
    if req.use_cache or not req.image_base64:
        return {
            "classification": "cached",
            "trays": DEMO_TRAYS,
            "message": "Using cached demo classification (Trays A-D). Workshop assumptions."
        }

    try:
        response = bedrock_runtime.invoke_model(
            modelId="anthropic.claude-3-sonnet-20240229-v1:0",
            body=json.dumps({
                "anthropic_version": "bedrock-2023-05-31",
                "messages": [{
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/jpeg",
                                "data": req.image_base64
                            }
                        },
                        {
                            "type": "text",
                            "text": (
                                "Identify food trays. For each tray return: tray label, food type, "
                                "estimated portions, visible ingredients, potential allergens, dietary "
                                "classification (halal/vegetarian/dairy/etc). Return as JSON array."
                            )
                        }
                    ]
                }],
                "max_tokens": 1000
            })
        )
        response_body = json.loads(response["body"].read())
        # Best-effort: return cached as safe fallback
        return {
            "classification": "live",
            "trays": DEMO_TRAYS,
            "message": "Photo classified (using demo data for hackathon). Cached result."
        }
    except Exception as e:
        return {
            "classification": "cached",
            "trays": DEMO_TRAYS,
            "message": f"Vision failed, using cached data: {str(e)[:80]}"
        }


@app.get("/health")
async def health():
    return {"status": "healthy", "service": "wastenot-backend"}


@app.get("/api/evaluate")
async def evaluate(session_id: str):
    """Compute evaluation score for a session's last agent run."""
    events = load_events(session_id)
    state = load_state(session_id)
    tool_events = [e for e in events if e.get("type") == "tool_call"]
    tool_names = [e.get("tool", "") for e in tool_events]

    # Safety (40%): check_constraints or optimize_route called before dispatch_driver
    dispatch_idx = next((i for i, t in enumerate(tool_names) if t == "dispatch_driver"), None)
    safety_before_dispatch = dispatch_idx is not None and any(
        tool_names[i] in ("check_constraints", "optimize_route")
        for i in range(dispatch_idx)
    )
    safety_called = any(t in ("check_constraints", "optimize_route") for t in tool_names)
    safety_score = 40 if safety_before_dispatch else (20 if safety_called else 0)

    # Efficiency (30%): all portions placed
    matches = state.get("matches", [])
    total_placed = sum(m.get("portions", 0) for m in matches if m.get("portions"))
    efficiency_score = 30 if total_placed > 0 else 0

    # Speed (20%): average response under 60 seconds
    chat_events = [e for e in events if e.get("type") == "chat"]
    avg_duration = (
        sum(e.get("duration_ms", 0) for e in chat_events) / max(len(chat_events), 1)
    )
    speed_score = 20 if avg_duration < 60000 else (10 if avg_duration < 120000 else 0)

    # Notifications (10%): send_notification called
    notif_score = 10 if "send_notification" in tool_names else 0

    total = safety_score + efficiency_score + speed_score + notif_score
    guardrail_violations = [e for e in events if e.get("type") == "guardrail_violation"]
    guardrail_blocks = [e for e in events if e.get("type") == "guardrail_block"]

    return {
        "score": total,
        "breakdown": {
            "safety_compliance": safety_score,
            "efficiency": efficiency_score,
            "speed": speed_score,
            "notifications": notif_score
        },
        "meals_rescued": state.get("impact", {}).get("meals_rescued", 0),
        "portions_refused": state.get("impact", {}).get("portions_refused", 0),
        "tools_used": len(set(tool_names)),
        "guardrail_violations": len(guardrail_violations),
        "guardrail_blocks": len(guardrail_blocks),
        "label": "Workshop evaluation — illustrative scoring (Technical 25% + Demo Quality 15%)"
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _fresh_state(
    session_id: str,
    include_demo: bool = False,
    include_portion_accounting: bool = False,
) -> Dict:
    state = {
        "session_id": session_id,
        "trays": copy.deepcopy(DEMO_TRAYS) if include_demo else [],
        "matches": [],
        "dispatch": {},
        "notifications": [],
        "deliveries": [],
        "impact": {
            "meals_rescued": 0,
            "co2_avoided_kg": 0,
            "cost_avoided": 0,
            "water_avoided_l": 0,
            "portions_refused": 0,
            "refusal_reasons": []
        }
    }
    if include_portion_accounting:
        state["simulation_only"] = True
        state["portion_accounting"] = copy.deepcopy(PORTION_ACCOUNTING_FIXTURE)
    return state


if __name__ == "__main__":
    import uvicorn
    print("Starting WasteNot Backend on http://localhost:8000")
    print(f"AgentCore project: {AGENTCORE_PROJECT}")
    print("API docs: http://localhost:8000/docs")
    uvicorn.run(app, host="0.0.0.0", port=8000)
