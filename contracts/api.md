# WasteNot Backend API Contract

## Base URL
`http://localhost:8000` (backend proxy server)

---

## Endpoints Summary

| Endpoint | Method | Purpose | Auth |
|----------|--------|---------|------|
| `/api/chat` | POST | Send prompt to agent, get response with tool calls | None |
| `/api/events` | GET | Retrieve reasoning events (tool calls log) | None |
| `/api/state` | GET | Get current session state, including live portion accounting when available | None |
| `/api/reset` | POST | Start an empty session or load an explicitly named local fixture | None |
| `/api/classify` | POST | Classify photo using Bedrock vision (or return cached demo data) | None |

---

## 1. POST /api/chat

**Purpose**: Send user prompt to WasteNotAgent runtime, capture tool calls to events table.

**Request**:
```json
{
  "prompt": "We have 4 trays ready. Analyze and dispatch.",
  "session_id": "demo-123",
  "language": "en",
  "donor_id": "DON-01",
  "image_base64": "optional base64 string for photo"
}
```

`donor_id` is optional for chat, but required by the agent before it registers surplus, confirms a delivery, or requests donor impact. If omitted, the agent should ask instead of assuming a donor.
`language` is optional (`en` or `ar`, default `en`). Arabic requests receive an instruction to respond in Arabic while preserving food names, identifiers, tool parameters, and safety meaning.

**Response**:
```json
{
  "response": "Agent's text response",
  "session_id": "demo-123",
  "tool_calls": [
    {
      "tool": "check_constraints",
      "timestamp": "2026-12-11T21:42:15Z",
      "input_summary": "4 trays, travel times calculated",
      "result_summary": "3 valid, 1 refused (dairy exceeded 2hr limit)",
      "duration_ms": 342
    }
  ],
  "status": "complete"
}
```

**Flow**:
1. If `image_base64` present, call `/api/classify` internally first
2. Build prompt with tray data (from photo or cached)
3. Invoke `agentcore invoke --runtime WasteNotAgent --payload {...}`
4. Parse tool calls from agent trace
5. Write each tool call to events table: `{type: "tool_call", tool, reason, input_summary, result_summary, timestamp, session_id}`
6. Return agent response + tool_calls array

---

## 2. GET /api/events

**Purpose**: Retrieve reasoning log for UI display (live tool call feed).

**Query Parameters**:
- `session_id` (required): Filter events by session
- `limit` (optional, default 50): Max events to return
- `since` (optional): ISO timestamp, only events after this

**Response**:
```json
{
  "events": [
    {
      "event_id": "evt_abc123",
      "type": "tool_call",
      "tool": "check_constraints",
      "reason": "Validating food safety for 4 trays before dispatch",
      "input_summary": "Trays A-D, cooked 40-180 mins ago, 3 recipients",
      "result_summary": "A/B/C valid with tokens, D refused: dairy exceeded 2hr window",
      "timestamp": "2026-12-11T21:42:15.342Z",
      "session_id": "demo-123",
      "duration_ms": 342
    },
    {
      "event_id": "evt_abc124",
      "type": "tool_call",
      "tool": "dispatch_driver",
      "reason": "Assigning driver for 3-stop route with perishability priority",
      "input_summary": "Pickup: Cedar Ave, Stops: REC-01 (Tray A), REC-02 (Tray B), REC-03 (Tray C)",
      "result_summary": "Driver DRV-001 assigned, ETA 15/30/45 mins",
      "timestamp": "2026-12-11T21:42:18.891Z",
      "session_id": "demo-123",
      "duration_ms": 198
    }
  ],
  "total": 2
}
```

**DynamoDB Table Schema** (`wastenot-events`):
```
Partition Key: session_id (String)
Sort Key: timestamp (String, ISO 8601)
Attributes:
  - event_id (String, UUID)
  - type (String: "tool_call" | "notification" | "delivery_confirmed")
  - tool (String, if type=tool_call)
  - reason (String, why this tool was called)
  - input_summary (String, <50 chars)
  - result_summary (String, <100 chars)
  - duration_ms (Number)
  - metadata (Map, flexible extra data)
```

---

## 3. GET /api/state

**Purpose**: Get current state for UI rendering (trays, matches, deliveries, impact, and live portion accounting when a route has been planned).

**Query Parameters**:
- `session_id` (required)

**Response**:
```json
{
  "session_id": "demo-123",
  "trays": [
    {
      "id": "A",
      "food_type": "chicken biryani",
      "portions": 25,
      "dietary_info": "halal",
      "allergens": ["cashews"],
      "cooked_mins_ago": 45,
      "safe_window_mins": 120,
      "remaining_mins": 75,
      "status": "matched",
      "matched_to": "REC-01"
    },
    {
      "id": "D",
      "food_type": "cream dessert",
      "portions": 12,
      "cooked_mins_ago": 180,
      "safe_window_mins": 120,
      "remaining_mins": -60,
      "status": "refused",
      "refusal_reason": "Dairy dessert exceeded 2-hour safe holding time (3 hours elapsed)"
    }
  ],
  "matches": [
    {
      "tray_id": "A",
      "recipient_id": "REC-01",
      "recipient_name": "Cedar Avenue Shelter",
      "distance_km": 1.15,
      "travel_time_mins": 8,
      "dietary_match": true,
      "check_token": "tok_abc123"
    }
  ],
  "dispatch": {
    "driver_id": "DRV-001",
    "status": "en_route",
    "route": [
      {
        "stop": 1,
        "recipient_id": "REC-01",
        "tray_ids": ["A"],
        "eta_mins": 15,
        "status": "pending"
      }
    ]
  },
  "notifications": [
    {
      "notification_id": "ntf_123",
      "recipient_id": "REC-01",
      "language": "ar",
      "sent_at": "2026-12-11T21:42:20Z",
      "items": "25 portions biryani, يحتوي على: الكاجو"
    }
  ],
  "deliveries": [
    {
      "delivery_id": "del_123",
      "recipient_id": "REC-01",
      "tray_id": "A",
      "portions": 25,
      "confirmed": true,
      "confirmed_at": "2026-12-11T22:05:00Z"
    }
  ],
  "impact": {
    "meals_rescued": 25,
    "co2_avoided_kg": 62.5,
    "cost_avoided": 75,
    "water_avoided_l": 25000,
    "portions_refused": 0,
    "refusal_reasons": []
  },
  "portion_accounting": {
    "status": "open",
    "available_portions": 50,
    "planned_portions": 40,
    "delivered_portions": 25,
    "pending_confirmation_portions": 15,
    "safety_refused_portions": 0,
    "unplaced_portions": 10,
    "unaccounted_portions": 0,
    "overaccounted_portions": 0,
    "closeout_complete": false,
    "batches": [
      {
        "batch_id": "route-call-id",
        "food_type": "food",
        "offered_portions": 50,
        "planned_portions": 40,
        "safety_refused_portions": 0,
        "unplaced_portions": 10,
        "needs_review": false
      }
    ]
  }
}
```

The live ledger is created from `optimize_route` results, not from `register_surplus`. Its planned amount remains pending until recipient-confirmed `confirm_delivery` results are recorded. Safety refusals are distinct from portions with no eligible recipient; if the route result omits refusal quantities, close-out is marked `needs_review`. The synthetic fixture has a separate schema and remains simulation-only.

**Storage**: Store state in `wastenot-events` table with `type: "state_snapshot"` or in-memory cache keyed by session_id.

---

## 4. POST /api/reset

**Purpose**: Start a new session. `empty` is the live-agent path; `demo` loads the Tray A-D sample; `portion-accounting` loads a synthetic QA-only fixture. The UI offers English and Arabic controls and sends the selected language with chat requests.

**Request**:
```json
{
  "scenario": "empty"
}
```

**Response**:
```json
{
  "session_id": "demo-456",
  "trays": [],
  "message": "New empty command session started."
}
```

To explicitly load demo data, request `"scenario": "demo"`. The response then includes the sample trays:
```json
{
  "session_id": "demo-456",
  "trays": [
    {
      "id": "A",
      "food_type": "chicken biryani",
      "portions": 25,
      "dietary_info": "halal",
      "allergens": ["cashews"],
      "cooked_mins_ago": 45
    },
    {
      "id": "B",
      "food_type": "steamed vegetable rice",
      "portions": 15,
      "dietary_info": "low-salt",
      "allergens": [],
      "cooked_mins_ago": 40
    },
    {
      "id": "C",
      "food_type": "lentil and vegetable stew",
      "portions": 10,
      "dietary_info": "vegetarian",
      "allergens": [],
      "cooked_mins_ago": 40
    },
    {
      "id": "D",
      "food_type": "cream-based dessert",
      "portions": 12,
      "dietary_info": "dairy",
      "allergens": ["milk"],
      "cooked_mins_ago": 180
    }
  ],
  "message": "Demo scenario reset."
}
```

The UI's **Load accounting fixture** button requests `"scenario": "portion-accounting"`. It returns a local-only synthetic allocation summary:
```json
{
  "session_id": "demo-789",
  "scenario": "portion-accounting",
  "simulation_only": true,
  "portion_accounting": {
    "available_portions": 50,
    "allocations": [
      {"recipient_id": "FIXTURE-SHELTER", "recipient_name": "Synthetic shelter", "portions": 25, "status": "pending_confirmation"},
      {"recipient_id": "FIXTURE-HOME", "recipient_name": "Synthetic community home", "portions": 15, "status": "pending_confirmation"}
    ],
    "delivered_portions": 0,
    "refused_portions": 0,
    "pending_confirmation_portions": 40,
    "unplaced_portions": 10,
    "unaccounted_portions": 0
  }
}
```

This scenario never invokes AgentCore or AWS tools. `POST /api/chat` for a fixture session returns HTTP 409. It must not be used as evidence of live matching, delivery, notification, or impact.

**Actions**:
1. Generate new UUID for session_id
2. Clear all events for old sessions (optional, or just ignore)
3. Reset in-memory state cache
4. Return no trays for `empty`; Tray A-D for `demo`; or the synthetic accounting summary for `portion-accounting`
5. Mark `portion-accounting` as simulation-only and reject chat requests for that session
6. **DO NOT** touch `workshop-wastenot-recipients` table

---

## 5. POST /api/classify

**Purpose**: Classify photo using Bedrock vision or return cached demo classification.

**Request**:
```json
{
  "image_base64": "base64-encoded-image-data",
  "use_cache": true
}
```

**Response**:
```json
{
  "classification": "cached",
  "trays": [
    {
      "tray_label": "A",
      "food_type": "chicken biryani",
      "estimated_portions": 25,
      "visible_ingredients": ["rice", "chicken", "nuts"],
      "allergens_detected": ["cashews"],
      "dietary_guess": "halal",
      "confidence": "cached_demo_data"
    }
  ],
  "message": "Using cached demo classification. Upload feature available for custom photos."
}
```

**Flow**:
1. If `use_cache: true` or image parsing fails, return hardcoded Tray A-D classification
2. Otherwise, call Bedrock `anthropic.claude-3-sonnet` with vision:
   ```python
   bedrock.invoke_model(
       modelId="anthropic.claude-3-sonnet-20240229-v1:0",
       body=json.dumps({
           "anthropic_version": "bedrock-2023-05-31",
           "messages": [{
               "role": "user",
               "content": [
                   {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": image_base64}},
                   {"type": "text", "text": "Identify food trays. For each tray return: tray label, food type, estimated portions, visible ingredients, potential allergens, dietary classification (halal/vegetarian/dairy/etc)."}
               ]
           }],
           "max_tokens": 1000
       })
   )
   ```
3. Parse vision response into structured tray array
4. Return with `classification: "live"` or `"cached"`

---

## Error Responses

All endpoints return errors in this format:
```json
{
  "error": "Error message",
  "code": "ERROR_CODE",
  "details": {}
}
```

HTTP Status Codes:
- 200: Success
- 400: Bad request (missing required fields)
- 500: Server error (agent invoke failed, DB error, etc.)

---

## Implementation Notes

### Backend Proxy (Python Flask/FastAPI)
- Port 8000
- CORS enabled for localhost:3000 (React dev server)
- Wraps AgentCore CLI invoke: `subprocess.run(['agentcore', 'invoke', ...])`
- DynamoDB client for wastenot-events table
- Bedrock client for vision classification

### DynamoDB Table Creation
```bash
aws dynamodb create-table \
  --table-name wastenot-events \
  --attribute-definitions \
    AttributeName=session_id,AttributeType=S \
    AttributeName=timestamp,AttributeType=S \
  --key-schema \
    AttributeName=session_id,KeyType=HASH \
    AttributeName=timestamp,KeyType=RANGE \
  --billing-mode PAY_PER_REQUEST \
  --region us-west-2
```

### Tool Call Capture
Parse `agentcore traces runtime get <trace-id>` JSON output to extract tool calls, then write to events table.

### Session Management
- Frontend generates session_id on mount (UUID)
- Reset button calls `/api/reset` to get new session_id
- All subsequent requests use that session_id

---

## UI Integration Points

**Stage 1 (Capture)**: 
- POST /api/classify with photo → get trays
- Display trays with allergens

**Stage 2 (Confirm)**:
- Show allergen warnings
- POST /api/chat with "confirm trays" prompt

**Stage 3 (Discover)**:
- Display recipients from /api/state matches

**Stage 4 (Plan)**:
- Show tray→recipient table from /api/state
- Countdown timers use remaining_mins
- Refused items highlighted

**Stage 5 (Dispatch)**:
- POST /api/chat with "dispatch driver" prompt
- GET /api/events for reasoning feed

**Stage 6 (Notify)**:
- GET /api/state notifications array

**Stage 7 (Arrival)**:
- POST /api/chat with "confirm delivery for REC-01" prompt

**Stage 8 (Impact)**:
- GET /api/state impact object

**Reasoning Panel (R6)**:
- Poll GET /api/events every 2 seconds
- Display tool calls in chronological order

---

## Demo Flow Validation

**Expected API call sequence**:
1. `POST /api/reset` → session_id
2. `POST /api/classify` → trays A-D
3. `POST /api/chat` "analyze 4 trays" → check_constraints called
4. `GET /api/state` → see refused tray D
5. `POST /api/chat` "confirm and dispatch" → dispatch_driver + send_notification called
6. `GET /api/events` → 3+ tool calls logged
7. `POST /api/chat` "confirm delivery REC-01" → confirm_delivery called
8. `GET /api/state` → impact shows 50 meals, 12 refused

---

**Contract complete. Ready for parallel implementation: Backend (R1-R3+R6) + UI against contract.**
