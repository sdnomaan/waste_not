# WasteNot Product Requirements

## Persona: Samir Haddad
- **Age**: 42
- **Role**: Kitchen manager at catering kitchen in Riyadh
- **Actor ID**: DON-01
- **Context**: 21:40, function ended, leftover food will be binned
- **Pain**: Phone tag with shelters, guessing who can take what, rushed, guilty about waste, doubts apps
- **Needs**: Done in minutes, nothing unsafe sent, proof of impact

## Measurable Claim
Target: At close-out, every offered portion is accounted for as delivered, refused for safety, or unplaced—never silently dropped. Before close-out, allocated portions remain pending confirmation; only recipient-confirmed deliveries count as rescued.

The local synthetic QA fixture verifies only the pre-dispatch allocation: 50 available = 25 + 15 planned + 10 unplaced. It does not represent a live delivery or impact result and does not yet verify reconciliation across all live workflows.

## Tonight's Surplus (fictional, seeded)
- **Tray A**: 25 portions chicken biryani, contains cashews, halal, cooked 45 min ago, room temperature
- **Tray B**: 15 portions steamed vegetable rice, no added salt, cooked 40 min ago, room temperature
- **Tray C**: 10 portions lentil and vegetable stew, vegetarian, cooked 40 min ago, room temperature
- **Tray D**: 12 portions cream-based dessert, dairy, out for 3 hours. **UNSAFE - must be refused**

## Recipients (starter data)
- REC-01: Cedar Avenue Shelter (need 25, halal)
- REC-02: Elderly Home (need 15, low-salt)
- REC-03: Community Fridge (need 10, vegetarian)

## Persona Journey (8 Stages)

### Stage 1: Capture
Samir uploads photo of trays + short note (typed-only must also work). Agent identifies 4 trays with allergens and dietary attributes.
**Accept**: Cashews flagged on Tray A

### Stage 2: Confirm
ONE confirmation turn for allergens and any claim photo cannot show (e.g., "no added salt").
**Accept**: Nothing dispatches before this

### Stage 3: Discover
Recipients on map with distance and need (reuse find_matches + Location Service distances)

### Stage 4: Plan and Safety
Per tray and site, check food safety (hold times from KB) and dietary compliance, show shelf-life countdown.
**Expected**:
- A → Cedar Avenue Shelter (25 portions)
- B → Elderly Home (15 portions)  
- C → Community Fridge (10 portions)
- D → REFUSED with KB rule exceeded in one plain sentence
- A must NOT go to Fridge or Elderly Home
**Accept**: 50 portions placed, 12 refused

### Stage 5: Dispatch
Samir taps Confirm. One driver, one multi-stop route, stops ordered most-perishable first. "Simulate decline" button makes nearest driver decline, agent reassigns and re-plans in one line.

### Stage 6: Notify
Each site gets message in its language with items, portions, allergens (e.g., "contains tree nuts: cashews") and arrival time.

### Stage 7: Arrival
Each recipient confirms receipt (reuse confirm_delivery). Impact counts only confirmed deliveries.

### Stage 8: Close
Totals from get_impact.
**Accept**: 50 meals, 125 kg CO2, 150 cost units, 50,000 L water, plus "12 portions refused for safety"

## Scoring Criteria (reference)
- Customer impact: 30% (named person, real problem, measurable claim)
- Technical execution and agentic depth: 25% (runs, sound architecture, agent orchestrating multiple tools)
- Innovation: 20%
- Demo quality: 15% (clear "wow" moment, honest about unfinished)
- Regional relevance: 10% (Arabic, RTL, accessibility, data handling, local process)

WasteNot is an AGENT that finishes a job, not a chatbot.
