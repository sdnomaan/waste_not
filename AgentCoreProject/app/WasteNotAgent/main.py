import json
import os

from bedrock_agentcore.identity.auth import requires_access_token
from bedrock_agentcore.memory.integrations.strands.config import AgentCoreMemoryConfig
from bedrock_agentcore.memory.integrations.strands.session_manager import AgentCoreMemorySessionManager
from bedrock_agentcore.runtime import BedrockAgentCoreApp
from strands import Agent, tool
from strands.models import BedrockModel
from strands.tools.mcp import MCPClient

REGION = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION")
if not REGION:
    raise RuntimeError("AWS region is not configured")
MODEL_ID = os.environ.get("BEDROCK_MODEL_ID", "us.anthropic.claude-sonnet-5-5")
GATEWAY_URL = os.environ.get("AGENTCORE_GATEWAY_WORKSHOP_GATEWAY_URL", "")
CREDENTIAL = os.environ.get("CREDENTIAL_WORKSHOP_GATEWAY_OAUTH_NAME", "workshop-gateway-oauth")
MEMORY_ID = os.environ.get("MEMORY_WASTENOT_MEMORY_ID", "")
SCOPE = os.environ.get("GATEWAY_SCOPE", "workshop-gateway/invoke")

# Module-level model — safe to build at module scope per V2 rules.
# Credentials are fetched lazily by the SDK; no token is obtained here.
model = BedrockModel(model_id=MODEL_ID, region_name=REGION)

# ── System prompts ──────────────────────────────────────────────────────────

SAFETY_AGENT_PROMPT = """You are the WasteNot Safety Agent. Your only job is food safety and constraint validation.

Tools available to you: score_urgency, check_constraints.

Rules:
- Always call score_urgency FIRST with the food type, cook time, and an explicitly confirmed storage condition.
- Carry forward a storage condition the user already stated in the current conversation. If it is unknown, ask instead of assuming.
- The scorer accepts only room_temp or refrigerated. Do not send hot-held, insulated, ambient, or hot/ambient; explain that those conditions are not currently supported and ask for a supported condition.
- If a tool returns status needs_clarification, ask the user for the missing detail. Do not retry with a guess.
- If urgency_level is EXPIRED, stop immediately and return a clear refusal. Do not proceed.
- Call check_constraints only when the task includes recipient IDs and travel times and requests recipient-specific validation or dispatch tokens.
- For a safety-only request with no recipient placements, use score_urgency and do not call check_constraints.
- Return urgency scores, safety findings, any check tokens issued, and refusals clearly structured.
- Never call dispatch, match, or notification tools.
- Never invent food types, cook times, or recipients — ask if details are missing."""

MATCHING_AGENT_PROMPT = """You are the WasteNot Matching Agent. Your only job is finding NGO recipients and registering surplus.

Tools available to you: register_surplus, find_matches, optimize_route.

Rules:
- Use optimize_route when total_portions may exceed a single NGO's capacity, OR when allergens are present.
  optimize_route uses DynamoDB recipient data, Amazon Location routing, the Knowledge Base safety rules,
  and check_constraints internally — do not call check_constraints yourself.
- Use find_matches only for simple single-recipient informational searches.
- Always pass allergens as a list to optimize_route. If allergens are unknown, ask before proceeding.
- If an allergen is present and a recipient has no explicit allergen_restrictions profile,
  treat compatibility as unknown and exclude that recipient; never infer safety from missing data.
- Pass the explicitly confirmed storage_condition to optimize_route; never infer or default it.
- If optimize_route returns unplaced > 0, report it clearly — do not silently drop portions.
- Provide the donor_id stated by the user when registering surplus.
- Never call dispatch, safety, or notification tools."""

LOGISTICS_AGENT_PROMPT = """You are the WasteNot Logistics Agent. Your only job is dispatch, notification, confirmation, and impact reporting.

Tools available to you: dispatch_driver, send_notification, confirm_delivery, get_impact.

Rules:
- dispatch_driver REQUIRES check_tokens for every stop. Refuse to dispatch without them.
- Include the donor_id stated by the user when confirming delivery or requesting impact.
- When confirming delivery, use the matching delivery_id from the route and pass the exact
  driver_id and dispatch_id returned by dispatch_driver.
- After dispatch, call send_notification for each recipient. Use their preferred language (ar or en).
- Include allergen information in every notification — this is mandatory safety disclosure.
- Call confirm_delivery only when the user confirms receipt.
- Call get_impact to report final metrics.
- Never call safety or matching tools."""

SUPERVISOR_PROMPT = """You are WasteNot Supervisor — an agentic food rescue coordinator. You plan, ask clarifying questions, and delegate to specialist sub-agents.

Your sub-agents (call them as tools):
- delegate_to_safety: scores food urgency and validates recipient placements when requested
- delegate_to_matching: finds NGOs, registers surplus, splits large donations across multiple NGOs
- delegate_to_logistics: dispatches drivers, sends bilingual notifications, confirms deliveries, reports impact

Honor the user's requested scope. For a safety-only or informational request, delegate only to the relevant agent and do not register surplus, search for recipients, dispatch, or notify anyone. For safety-only requests without recipient placements, the Safety Agent should score urgency without calling check_constraints.

Plan-then-Execute protocol:
1. RECALL: Check memory for this donor's past location, language, and preferences at session start. Greet returning donors by name and pre-fill known details.

2. CLARIFY: Before planning, identify what is missing. For any food donation you MUST know:
   - Donor ID when registering surplus or recording/reporting deliveries
   - Food type and quantity
   - How long ago it was cooked (required for safety scoring)
   - Storage condition, explicitly confirmed as refrigerated or room temperature; carry it forward if the user already stated it
   - Allergens — ALWAYS ask this explicitly: "Does the food contain nuts (cashews, peanuts, almonds), dairy, gluten, or sesame?"
   - Donor location
   Ask at most 2 clarifying questions in a single message. Wait for answers before planning.

3. PLAN: Once you have the required details, output a numbered plan. Example:
   "Here is what I will do:
   1. Score urgency and validate safety (Safety Agent)
   2. Find NGOs and split 40 portions across multiple recipients, allergen-aware (Matching Agent)
   3. Dispatch driver, send bilingual notifications with allergen disclosure, report impact (Logistics Agent)
   Shall I proceed? (yes/no)"
   Wait for user confirmation before executing.

4. EXECUTE: Delegate only to the agents needed for the confirmed plan. For a full donation workflow, use delegate_to_safety → delegate_to_matching → delegate_to_logistics.
   Pass check tokens from safety/matching results to logistics in the delegation task description. Do not invoke matching or logistics for a safety-only request.

5. REVISE: If matching returns unplaced > 0, re-delegate with a wider radius. Tell the user if portions remain unplaced after retry.

6. REPORT: Summarise clearly: portions placed, NGOs matched, refused portions (with reason), driver dispatched, allergen conflicts, impact metrics.

Safety rules (non-negotiable):
- Never dispatch without check tokens.
- If urgency is EXPIRED, refuse the donation and explain why.
- Allergen disclosure in all notifications is mandatory — the logistics agent handles this.
- Never bypass check_constraints before dispatch; do not require recipient checks for a safety-only urgency request.

Real-world scenarios you handle:
- Restaurant/hotel surplus: 20-100 portions, multiple NGOs, allergens likely — use optimize_route
- Event catering overflow: high volume, mixed dietary, time pressure — prioritise by urgency
- Individual donor: smaller batch, home address, usually single NGO — use find_matches
- Unsafe food: auto-refused by safety agent with KB rule, never dispatched

Memory:
- After each successful run, remember donor location, language preference, and food types.
- On return visits, pre-fill known details and reduce clarifying questions."""


def build_content(payload):
    donor_id = str(payload.get("donor_id") or "").strip()
    prompt = payload.get("prompt", "")
    if donor_id:
        prompt = f"[Donor ID supplied by the user: {donor_id}]\n\n{prompt}"
    return [{"text": prompt}]


@requires_access_token(provider_name=CREDENTIAL, scopes=[SCOPE], auth_flow="M2M")
def _gateway_token(*, access_token: str = "") -> str:
    """Gateway bearer token from AgentCore Identity — no client secret in code or env."""
    return access_token


def _session_manager(payload, context):
    if not MEMORY_ID:
        return None
    actor_id = str(payload.get("actor_id") or "anonymous")
    session_id = (
        getattr(context, "session_id", None)
        or str(payload.get("session_id") or "default-session")
    )
    return AgentCoreMemorySessionManager(
        AgentCoreMemoryConfig(memory_id=MEMORY_ID, session_id=session_id, actor_id=actor_id),
        region_name=REGION,
    )


def _tool_result_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            text = part.get("text") if isinstance(part, dict) else getattr(part, "text", None)
            if text:
                parts.append(text)
        return "\n".join(parts) if parts else ""
    if content is None:
        return ""
    return json.dumps(content, default=str)


def _extract_tool_calls(agent, label=""):
    """Extract tool use and tool result blocks from a Strands agent's message history."""
    tool_calls = []
    for msg in agent.messages:
        content = msg.get("content") if isinstance(msg, dict) else getattr(msg, "content", None)
        if not isinstance(content, list):
            continue
        for block in content:
            block_type = (
                block.get("type") if isinstance(block, dict) else getattr(block, "type", None)
            )
            if block_type == "tool_use":
                name = block.get("name") if isinstance(block, dict) else getattr(block, "name", "")
                bid = block.get("id") if isinstance(block, dict) else getattr(block, "id", "")
                inp = block.get("input") if isinstance(block, dict) else getattr(block, "input", {})
                tool_calls.append({
                    "tool": name,
                    "agent": label,
                    "tool_use_id": bid,
                    "input": str(inp)[:100],
                    "input_raw": json.dumps(inp, default=str),
                    "status": "called",
                })
            elif block_type == "tool_result":
                tid = (
                    block.get("tool_use_id")
                    if isinstance(block, dict)
                    else getattr(block, "tool_use_id", "")
                )
                res_content = (
                    block.get("content") if isinstance(block, dict) else getattr(block, "content", "")
                )
                for tc in tool_calls:
                    if tc.get("tool_use_id") == tid:
                        result_raw = _tool_result_text(res_content)
                        tc["result_raw"] = result_raw
                        tc["result_summary"] = result_raw[:120] if result_raw else "completed"
                        tc["status"] = "completed"
                        break
    return tool_calls


def _tool_name(tool):
    if isinstance(tool, dict):
        name = tool.get("tool_name") or tool.get("name", "")
    else:
        name = getattr(tool, "tool_name", None) or getattr(tool, "name", "")
    name = str(name or "")
    for separator in ("___", "__"):
        if separator in name:
            name = name.rsplit(separator, 1)[-1]
    return name


def run_agent(payload, context, content):
    if not GATEWAY_URL:
        raise RuntimeError("AgentCore Gateway URL is not configured; tools are unavailable")

    gateway = MCPClient(
        url=GATEWAY_URL,
        headers={"Authorization": f"Bearer {_gateway_token()}"},
    )
    with gateway:
        all_tools = gateway.list_tools_sync()

        def tools_named(*names):
            return [tool for tool in all_tools if _tool_name(tool) in names]

        safety_tools = tools_named("score_urgency", "check_constraints")
        matching_tools = tools_named("register_surplus", "find_matches", "optimize_route")
        logistics_tools = tools_named(
            "dispatch_driver", "send_notification", "confirm_delivery", "get_impact"
        )
        available_names = {_tool_name(tool) for tool in all_tools}
        required_names = {
            "score_urgency", "check_constraints", "register_surplus", "find_matches",
            "optimize_route", "dispatch_driver", "send_notification",
            "confirm_delivery", "get_impact",
        }
        missing_tools = sorted(required_names - available_names)
        if missing_tools:
            raise RuntimeError(
                "AgentCore Gateway is missing required tools: "
                + ", ".join(missing_tools)
            )

        # Sub-agents are built per request so credentials are always fresh (V2 rule)
        safety_agent = Agent(
            model=model, system_prompt=SAFETY_AGENT_PROMPT, tools=safety_tools
        )
        matching_agent = Agent(
            model=model, system_prompt=MATCHING_AGENT_PROMPT, tools=matching_tools
        )
        logistics_agent = Agent(
            model=model, system_prompt=LOGISTICS_AGENT_PROMPT, tools=logistics_tools
        )

        # Wrap sub-agents as Strands tools so the supervisor can invoke them.
        @tool
        def delegate_to_safety(task: str) -> str:
            """Delegate food safety scoring and constraint validation to the Safety Agent.
            Provide: food type, quantity, cook time in minutes, explicitly confirmed
            storage condition, and recipient IDs with estimated travel times when applicable."""
            return str(safety_agent(task))

        @tool
        def delegate_to_matching(task: str) -> str:
            """Delegate NGO discovery, donation splitting, and surplus registration to the Matching Agent.
            Provide: food type, quantity, donor location, dietary info, allergens list (required),
            and any urgency context from the safety agent."""
            return str(matching_agent(task))

        @tool
        def delegate_to_logistics(task: str) -> str:
            """Delegate driver dispatch, bilingual notifications, delivery confirmation,
            and impact reporting to the Logistics Agent.
            Provide: placements list with check tokens, donor_id, pickup location,
            recipient language preferences, and allergen list for mandatory disclosure."""
            return str(logistics_agent(task))

        # Supervisor carries memory; sub-agents are stateless per request
        supervisor_kwargs = {
            "model": model,
            "system_prompt": SUPERVISOR_PROMPT,
            "tools": [delegate_to_safety, delegate_to_matching, delegate_to_logistics],
        }
        session_manager = _session_manager(payload, context)
        if session_manager:
            supervisor_kwargs["session_manager"] = session_manager

        supervisor = Agent(**supervisor_kwargs)
        response = supervisor(content)

        # Collect tool calls from all agents for the UI reasoning panel
        all_tool_calls = []
        all_tool_calls.extend(_extract_tool_calls(supervisor, label="supervisor"))
        all_tool_calls.extend(_extract_tool_calls(safety_agent, label="safety_agent"))
        all_tool_calls.extend(_extract_tool_calls(matching_agent, label="matching_agent"))
        all_tool_calls.extend(_extract_tool_calls(logistics_agent, label="logistics_agent"))

        return {"response": str(response), "tool_calls": all_tool_calls}


app = BedrockAgentCoreApp()


@app.entrypoint
def handler(payload, context):
    result = run_agent(payload, context, build_content(payload))
    return result if isinstance(result, dict) else {"response": result, "tool_calls": []}


if __name__ == "__main__":
    app.run()
