# WasteNot Technical Requirements

## Existing Deployment (VERIFIED)
- **Project**: /Users/aryadesai/WasteNot/AgentCoreProject
- **AgentCore CLI**: 1.6.0
- **Runtime**: WasteNotAgent (Strands, Python 3.14)
- **Model**: us.anthropic.claude-sonnet-5-5
- **Region**: us-west-2
- **Memory**: wastenot_memory (7-day expiry, USER_PREFERENCE)
- **Gateway**: workshop-gateway (MCP, Lambda target "wastenot", Cognito OAuth2 M2M + JWT)

## Existing Tools (DO NOT REBUILD)
1. register_surplus
2. find_matches
3. dispatch_driver
4. confirm_delivery
5. get_impact

## Existing Integrations
- DynamoDB: workshop-wastenot-recipients (3 recipients) - **DO NOT MODIFY**
- Bedrock KB: YQZUGLOFVT - **DO NOT MODIFY**
  - food-safety-guidelines.md (danger zone 5-60°C, safe holding times, refusal rules)
  - dietary-and-impact.md (constraints, allergen handling, matching rules, formulas)
- Amazon Location Service (geocoding, distance)
- CloudWatch (logs, traces)

## Knowledge Base Formulas (source of truth)
- **CO2 avoided**: portions × 2.5 kg
- **Cost avoided**: portions × 3.0 currency units
- **Water avoided**: portions × 1000 L
- **Cooked rice/grain**: 4 hours room temp, 1 day refrigerated
- **Cooked meat/poultry**: 2 hours room temp, 1 day refrigerated
- **Dairy-based**: 2 hours room temp, 1 day refrigerated
- **Vegetarian dishes**: 4 hours room temp, 2 days refrigerated

Label these as "workshop assumptions" in UI.

## Work Packages (EXTEND, DO NOT REBUILD)

### WP1: Safety Gate (HIGHEST PRIORITY)
Add `check_constraints` capability:
- Retrieves hold times from KB
- Checks: time_since_cooked + travel_time + 10min_buffer < safe_hold_time
- Checks dietary compliance for every tray/site pair
- Returns check_token
- **dispatch_driver MUST REJECT any stop without valid token** (enforced in Lambda, not just prompt)
- Cache KB values in JSON fallback, log which source was used

### WP2: Multi-Tray Flow
- Agent handles 4 trays in one run
- Split across 3 sites
- Refuse unsafe tray with explanation
- Multi-stop route, most-perishable first
- Simulated driver decline + reassignment

### WP3: Notify
- Add notify capability (mock delivery)
- Logged to store UI can read
- Arabic + English templates
- Include allergen disclosure

### WP4: Photo Classification
- Agent accepts photo (Bedrock vision)
- Output: trays with allergens + dietary attributes
- Fallback: typed note + cached classification if image passing is hard

### WP5: Web UI
- Simple, fast, mobile-first
- Arabic + English, RTL support
- Shows all 8 stages of journey
- Map view for recipients
- Shelf-life countdown timers
- "Simulate decline" button
- Impact dashboard
- NO login required for demo

## Invoke Pattern
```bash
agentcore invoke --runtime WasteNotAgent --payload '{"prompt":"...","actor_id":"DON-01"}'
```

## Architecture Principles
- Trust code over summaries - verify everything
- Never rebuild what exists
- Time goes into working demo, not docs
- Agent orchestrates multiple tools, not chatbot
- Safety checks enforced in Lambda code
- Use existing find_matches, confirm_delivery, get_impact
- NO data residency claims

## What NOT to Touch
- workshop-wastenot-recipients table
- Knowledge base YQZUGLOFVT
- Existing Lambda tools (extend only)
- agentcore.json runtime config (env vars only)
