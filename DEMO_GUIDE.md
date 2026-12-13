# WasteNot Command-Driven Local Guide

WasteNot now starts with an empty session. Enter natural-language instructions in the chat; there is no required stage sequence and no sample donation is loaded automatically.

## Start locally on Windows

Open two PowerShell terminals from the repository root.

Terminal 1:
```powershell
Set-Location backend
python server.py
```

Terminal 2:
```powershell
Set-Location ui
python -m http.server 3000
```

Open http://localhost:3000. The backend calls the configured AgentCore runtime, so agent requests require AWS credentials and the AgentCore CLI.

## Try your own requests

Use your own food, quantities, times, locations, and goals. For example:

- "Find nearby recipients for 20 portions of lentil soup cooked 45 minutes ago in Riyadh."
- "Check whether these 3 trays are still safe: ..."
- "Split 60 portions across eligible recipients within 10 km."
- "Dispatch the approved donations."
- "Show the impact from confirmed deliveries."

The agent should ask for missing details rather than assume them. Dispatch always requires a successful food-safety check and valid check tokens. Use **New conversation** to clear the conversation and start with no data.

## Demo fixture

The **Load accounting fixture** button starts an isolated QA session with 50 available portions, 25 and 15 planned for two synthetic recipients, and 10 unplaced. The UI labels it **SIMULATION ONLY**; it disables chat, and the backend rejects chat requests for that session. It does not invoke AgentCore or write AWS records. Its 40 planned portions are pending confirmation, not rescued, and its impact remains zero.

The fixture validates the portion reconciliation only. It is not a live-agent demo and does not satisfy a live-demo judging requirement.

## Live portion ledger

The live ledger is separate from the QA fixture. It is populated from actual `optimize_route` tool results and recomputed from recipient-confirmed `confirm_delivery` results. It shows available, planned, pending confirmation, delivered, safety-refused, unplaced, and unaccounted portions. Planned portions are not reported as rescued, and an incomplete refusal breakdown leaves the close-out marked for review.

The local source changes for the ledger and Lambda refusal quantities are not yet deployed. Deploy the backend/UI and Lambda updates before presenting this panel as live AWS behavior.

The UI language control switches the interface between English and Arabic (RTL) and sends the selected language preference with agent chat requests. Arabic copy is prototype text and should be reviewed by a native speaker before public use.

For the earlier Tray A-D fixture, `POST /api/reset` with `{"scenario":"demo"}` explicitly loads the sample trays. Normal UI sessions use `{"scenario":"empty"}`.

## Live-demo prerequisites

- The workshop administrator must provision `/app/workshop/wastenot/token-secret` as an SSM SecureString and allow the Lambda execution role to read/decrypt it. The participant role was denied `ssm:PutParameter`.
- For food with declared allergens, recipient records need an explicit allergen profile. Missing or empty profiles are now excluded rather than assumed safe.
- Configure and verify SNS subscribers before claiming that recipients received notifications.
- Run the deployed agent against the live seed data. Confirm delivery only after actual recipient receipt; calculate impact only from those confirmations.
- Current seed records are not the synthetic 25 + 15 recipient scenario. Do not change workshop tables for the fixture.

See [contracts/api.md](./contracts/api.md) for request and response shapes.
