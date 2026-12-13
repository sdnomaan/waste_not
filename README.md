# WasteNot - Food Rescue Coordination Agent

An AI-powered food rescue coordination system built on AWS AgentCore Runtime with Strands framework.

## 🎯 What is WasteNot?

WasteNot is an intelligent agent that coordinates food rescue operations in Riyadh, Saudi Arabia. It matches surplus food from donors with nearby recipients while respecting dietary constraints, dispatching drivers, and tracking impact metrics.

## ✅ Current Status

**Deployment**: AgentCore runtime and Gateway are deployed.
**Read-only checks**: Safety scoring and Riyadh recipient lookup have been exercised.
**Full live dispatch demo**: Blocked until the workshop administrator provisions the SSM token-signing secret.
**Portion ledger**: Live accounting is implemented in the local backend/UI, but the Lambda and application updates still need deployment before it is available in the judging environment.
**UI**: Local command-driven web UI with English/Arabic controls and RTL layout. Arabic translations are a prototype and need native-speaker review.

The local portion-accounting fixture is for QA only. It cannot invoke AWS tools or create delivery/impact records, and it is not evidence of a live demo.
For live route results, the portion ledger separates planned allocations, recipient-confirmed deliveries, safety refusals, unplaced portions, and anything unaccounted for. Planned allocations remain pending and are not counted as rescued until `confirm_delivery` records receipt. The ledger uses each `optimize_route` result once; deploy the backend, UI, and Lambda changes before relying on it in a live demo.

## 🚀 Quick Start

**Run locally on Windows** (use two PowerShell terminals):
```bash
cd backend
python server.py
```

```bash
cd ui
python -m http.server 3000
```

Open http://localhost:3000 and give WasteNot a task in natural language. New conversations start empty; no demo trays or staged workflow are loaded. Chat requests use the configured AgentCore runtime, so AWS credentials and the AgentCore CLI must be available. The UI and backend run locally.

For a fresh checkout, create the local AgentCore config files and replace their placeholders with your workshop resource identifiers:
```powershell
Copy-Item .\AgentCoreProject\agentcore\agentcore.example.json .\AgentCoreProject\agentcore\agentcore.json
Copy-Item .\AgentCoreProject\agentcore\aws-targets.example.json .\AgentCoreProject\agentcore\aws-targets.json
```
Keep those local config files, AWS credentials, and signing secrets out of Git.

**For CLI Testing:**
```bash
cd AgentCoreProject

# Check status
agentcore status

# Test multi-tray safety check
agentcore invoke --runtime WasteNotAgent --payload '{
  "prompt": "I have 4 trays. Check safety and match recipients.",
  "actor_id": "DON-01"
}'
```

## 📋 Key Capabilities

- ✅ **Safety Gate**: KB-driven validation with token enforcement (R1)
- ✅ **Multi-Tray Orchestration**: 4 trays → 3 deliveries + 1 refusal in one run (R2)
- ✅ **Smart Matching**: Distance, need, dietary compatibility with hard constraints
- ✅ **Bilingual Notifications**: Arabic RTL + English with allergen disclosure (R3)
- ✅ **Food Safety**: Integrated KB with safe holding times and refusal rules
- ✅ **Driver Dispatch**: Multi-stop routes sorted by perishability
- ✅ **Impact Tracking**: Meals rescued, CO2/cost/water avoided (KB formulas)
- ✅ **Memory & Sessions**: Per-user preferences and conversation context
- ✅ **Reasoning Panel**: Live tool call feed with timestamps (R6)
- ✅ **Command-Driven UI**: Natural-language requests select the work and tools
- ✅ **Safety Confirmation**: The agent asks when details or confirmation are needed

## 🛠️ Available Tools

1. `score_urgency` - Score holding-time urgency using Knowledge Base guidance
2. `check_constraints` - Validate recipient placements and issue signed check tokens
3. `register_surplus` - Register food against an existing donor record
4. `find_matches` - Find and rank nearby recipients
5. `optimize_route` - Split portions across recipients and prepare token-checked routes
6. `dispatch_driver` - Validate tokens, calculate route ETAs, and reserve a driver
7. `send_notification` - Publish bilingual allergen-disclosing alerts to SNS
8. `confirm_delivery` - Record recipient-confirmed deliveries
9. `get_impact` - Calculate impact from persisted confirmed deliveries

### AWS-backed tool behavior

The Gateway tools use the deployed AWS resources rather than demo-only success responses:

- DynamoDB supplies recipients and available drivers; surplus registrations and idempotent delivery confirmations are stored on the matching donor record. Assigned drivers become available again after all route stops are confirmed.
- Amazon Bedrock Knowledge Bases supply holding-time rules and impact formulas. Safety checks fail closed if a matching rule cannot be retrieved.
- Amazon Location Places geocodes pickup addresses, and Amazon Location Routes supplies road distance and travel-time estimates.
- Amazon SNS publishes bilingual delivery alerts to the configured pickup-alerts topic.
- Check tokens are signed using the required SSM token secret, so validation works across Lambda execution environments.

The UI has optional donor ID and browser-location inputs. Provide a donor ID for database writes and impact reports; without location access, include a pickup address in the chat. The local API proxy still keeps its UI session/event state in process memory, and photo classification remains a cached demo path.

Deploy the Lambda tool code separately from the AgentCore runtime and Gateway schema. Its execution role needs SSM parameter access, DynamoDB read/update access to the configured tables, Bedrock Knowledge Base retrieval, Amazon Location Places/Routes actions, and `sns:Publish` to the configured alerts topic. The backend/UI must also be restarted/reloaded to pick up source changes.

## 📊 Data Sources

### DynamoDB Tables
- **Recipients**: 3 organizations (shelter, elderly home, community fridge)
- **Donors**: Food establishments and organizations
- **Drivers**: Available delivery drivers

### Bedrock Knowledge Base
- Food safety guidelines (holding times, temperature zones)
- Dietary rules and impact formulas
- Allergen handling procedures

## 🏗️ Architecture

```
┌─────────────┐
│   User      │
└──────┬──────┘
       │
       v
┌─────────────────────┐
│  WasteNotAgent      │  ← Claude Sonnet 4.5
│  (Strands Runtime)  │  ← AgentCore Runtime
└──────┬──────────────┘
       │
       v
┌─────────────────────┐
│  MCP Gateway        │  ← OAuth2 (Cognito)
└──────┬──────────────┘
       │
       v
┌─────────────────────┐
│  Lambda Tools       │  ← 5 tools
└──────┬──────────────┘
       │
       v
┌─────────────────────────────────────┐
│  AWS Services                       │
│  • DynamoDB (recipients, donors)    │
│  • Bedrock KB (food safety docs)    │
│  • Location Service (geocoding)     │
│  • Memory (user preferences)        │
└─────────────────────────────────────┘
```

## 📁 Project Structure

```
WasteNot/
├── AgentCoreProject/           # Main agent project
│   ├── agentcore/              # Configuration
│   ├── app/WasteNotAgent/      # Agent runtime code
│   ├── lambda_functions/       # Tool implementations
│   └── tool_specs/             # Tool schemas
├── DEPLOYMENT_SUMMARY.md       # Detailed deployment info
├── QUICK_REFERENCE.md          # Command reference
└── README.md                   # This file
```

## 🔧 Development

### Local Development
```bash
cd AgentCoreProject
agentcore dev                    # Run with hot reload
agentcore dev --mode browser     # Open Agent Inspector
```

### Deploy Changes
```bash
agentcore deploy
```

### View Logs & Traces
```bash
agentcore logs runtime --name WasteNotAgent --since 30m
agentcore traces runtime list --name WasteNotAgent --since 30m
```

## 🧪 Example Interactions

### Query 1: Find Recipients
**Input**: "We have 40 portions of halal chicken biryani at Cedar Avenue, safe for 4 hours. Who should get it?"

**Agent Response**:
- Found Cedar Avenue Shelter (1.2 km away)
- Matches halal requirement ✓
- Can accept 25 portions
- Suggests widening search for remaining 15 portions

### Query 2: Full Workflow
**Input**: "List 40 portions of halal chicken biryani from DON-01, match recipients within 5 km, and dispatch a driver."

**Agent Actions**:
1. Finds eligible recipients within radius
2. Checks dietary compatibility
3. Calculates distances
4. Asks for confirmation before proceeding

### Query 3: Food Safety
**Input**: "What is the safe holding time for cooked rice?"

**Agent Response**: 
- Room temperature: 4 hours
- Refrigerated: 1 day
- Notes: Reheat thoroughly, risk of Bacillus cereus

## 🌟 Key Features

### Dietary Constraint Enforcement
Hard rule enforcement prevents matches that violate dietary requirements:
- Halal recipient → Only halal, vegetarian, or seafood
- Vegetarian → No meat, poultry, or fish
- Vegan → No animal products
- Low-salt → Lightly seasoned dishes only

### Proximity Matching
- Geocoding with Riyadh bias [24.7136, 46.6753]
- Haversine distance calculation
- Configurable search radius
- Sorted by distance and need

### Agentic Behavior
- Multi-step reasoning and planning
- Tool orchestration in logical sequence
- Confirmation before actions
- Context-aware recommendations

## 📈 Impact Metrics

Impact factors are retrieved from the configured Knowledge Base at runtime; they are not fixed in the Lambda:
- **Meals rescued**: Portions delivered
- **Cost avoided**: Knowledge Base formula
- **CO2 avoided**: Knowledge Base formula
- **Water saved**: Knowledge Base formula (optional)

Before presenting the workshop example of 40 meals and 52 kg CO2 avoided, verify that the deployed Knowledge Base returns the corresponding formula. Unit-test fixtures are not proof of the live impact value.

## 🔐 Security

- ✅ OAuth2 M2M authentication (Cognito)
- ✅ JWT-based Gateway authorization
- ✅ IAM role-based permissions
- ✅ No secrets in code or environment
- ✅ Credentials managed by AgentCore Identity

## 🗂️ Documentation

### For Hackathon Judges & Team
- **[DEMO_GUIDE.md](./DEMO_GUIDE.md)** - Local startup and command-driven usage
- **[IMPLEMENTATION_COMPLETE.md](./IMPLEMENTATION_COMPLETE.md)** - Historical prototype report (superseded; not live-demo evidence)
- **[EXTENSIONS_SPEC.md](./EXTENSIONS_SPEC.md)** - Requirements specification (approved)
- **[contracts/api.md](./contracts/api.md)** - Backend API contract (5 endpoints)

### For Development
- **[DEPLOYMENT_SUMMARY.md](./DEPLOYMENT_SUMMARY.md)** - Initial baseline deployment details
- **[QUICK_REFERENCE.md](./QUICK_REFERENCE.md)** - Essential commands and quick lookup
- **.kiro/steering/** - Product, tech, and safety requirements

### Key Links
- **UI**: http://localhost:3000 (start it with `python -m http.server 3000` from `ui`)
- **Backend API**: http://localhost:8000
- **API Docs**: http://localhost:8000/docs (FastAPI Swagger)

---

## 🎯 Hackathon readiness: steps 3–5

### 3. Frame the impact

- **Persona**: Samir Haddad, a kitchen manager at a Riyadh catering kitchen. He has prepared surplus near its safe holding deadline and cannot spend time calling recipients one by one.
- **Value claim (target)**: At close-out, every offered portion is accounted for as delivered, refused for safety, or unplaced—never silently dropped. Before close-out, allocated portions remain pending confirmation; only recipient-confirmed deliveries count as rescued.
- **Evidence status**: The local QA fixture checks the 50 = 25 + 15 + 10 allocation invariant. It does not prove accounting for all live workflows; a full live dispatch and close-out has not yet been verified.

### 4. Extend and differentiate

The current differentiators are:

1. Knowledge Base safety checks issue signed, expiring tokens; dispatch rejects stops without valid tokens.
2. Route optimization can split a donation across recipients and returns unplaced portions rather than hiding them. When food allergens are present, recipients without an explicit allergen profile are excluded; missing data is not treated as compatibility.
3. Bilingual notifications include allergen disclosures. Actual receipt depends on SNS topic subscriptions.

The local **portion-accounting fixture** is synthetic QA data: 50 available, 25 and 15 planned for two synthetic recipients, and 10 unplaced. It displays 40 as pending confirmation, not rescued, and is blocked from calling the live agent.

### 5. Live demo and submission

- The deployed AgentCore runtime and AWS-backed tools are the live path; the web UI and API proxy run locally.
- Read-only safety and matching checks have been exercised. The full dispatch path is currently blocked because AWS denied creation of `/app/workshop/wastenot/token-secret`. An administrator must provision the SSM SecureString; do not paste its value into chat.
- The SNS topic had no subscribers at the last preflight. Do not claim that notifications reached recipients until this is configured and verified.
- English/Arabic UI toggle and RTL layout are implemented locally. The Arabic prototype needs native-speaker review; it does not prove that the full live scenario works.
- Do not report meals or environmental impact from the synthetic fixture. Live impact must come from confirmed deliveries.

See [DEMO_GUIDE.md](./DEMO_GUIDE.md) for local startup, fixture use, and live-demo prerequisites. See [DEPLOYMENT_SUMMARY.md](./DEPLOYMENT_SUMMARY.md) for AWS setup details.

## 📞 Support & Resources

- **AgentCore Docs**: https://docs.aws.amazon.com/bedrock-agentcore/
- **Strands Framework**: https://github.com/awslabs/strands
- **Sample Agents**: https://github.com/awslabs/amazon-bedrock-agentcore-samples

## 📊 System Info

- **Account**: 733711313483
- **Region**: us-west-2
- **Model**: Claude Sonnet 4.5 (us.anthropic.claude-sonnet-5-5)
- **Runtime**: Python 3.14
- **Build**: CodeZip (direct deploy)
- **AgentCore CLI**: 1.6.0

---

**Built with AWS AgentCore Runtime + Strands + Amazon Bedrock**

*Project status reviewed December 13, 2026*
