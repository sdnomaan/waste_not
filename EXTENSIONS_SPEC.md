# WasteNot Extensions Specification

## Context
Extending deployed baseline (WasteNotAgent + 5 tools) for Samir's 4-tray journey.
Actor: DON-01, Recipients: REC-01/02/03, Time budget: 3 hours, feature freeze 2:30.

---

## REQUIREMENTS ONLY (Team Approval Needed)

### R1: Safety Gate with Token Validation
**User Need**: Refuse Tray D (dairy, 3hrs old) automatically per KB rule (dairy: 2hrs max room temp).

**Requirements**:
- New tool: `check_constraints(trays[], travel_times{})` 
  - Input: Array of {tray_id, food_type, cooked_mins_ago, dietary_info, allergens[], portions}
  - Input: Dict of {recipient_id: travel_time_mins}
  - Retrieves KB safe holding times (with JSON fallback cache)
  - Checks each tray: `cooked_mins_ago + travel_time + 10min buffer < safe_window`
  - Checks dietary compliance per KB rules
  - Returns: {valid_matches: [{tray_id, recipient_id, check_token}], refused: [{tray_id, reason}]}
- Modify `dispatch_driver` to REJECT stops without check_token (Lambda enforcement)
- Expected output for Samir's trays:
  - A→REC-01 (halal chicken biryani, 45min, within 2hr window) ✓
  - B→REC-02 (veg rice, 40min, within 4hr window) ✓
  - C→REC-03 (lentil stew veg, 40min, within 4hr window) ✓
  - D→REFUSED: "Dairy dessert exceeded 2-hour safe holding time (3 hours elapsed)"

**Accept Criteria**: 
- Tray D refused with KB rule in plain English
- dispatch_driver returns error if called without valid token
- Log shows KB source (live retrieve vs cached fallback)

---

### R2: Multi-Tray Orchestration
**User Need**: One prompt handles 4 trays → 3 deliveries + 1 refusal in under 2 minutes.

**Requirements**:
- Modify `register_surplus` to accept array of trays (or call 4 times - agent decides)
- Modify `dispatch_driver` to accept multi-stop route with priority order
  - Input: pickup location, stops array: [{recipient_id, tray_ids[], check_tokens[]}]
  - Sort stops by perishability: meat/dairy first, then vegetarian/grain
  - Return: {driver_id, route: [{stop_num, recipient_id, items[], eta_mins}]}
- Add "reassign" mode: if driver declines, pick next available driver and recalculate route
- Agent must orchestrate: check_constraints → find_matches → sort by perishability → dispatch_driver

**Accept Criteria**:
- 4 trays processed in one agent run
- 50 portions placed (25+15+10), 12 refused
- Route order: Stop 1 (Tray A biryani), Stop 2 (Tray B/C vegetarian)
- Simulated decline triggers reassignment in <5 seconds

---

### R3: Bilingual Notifications
**User Need**: Each recipient gets message with allergens in their language (Arabic for REC-01/02, English for REC-03).

**Requirements**:
- New tool: `send_notification(recipient_id, trays[], eta_mins, language)`
  - Templates: Arabic + English
  - Include: food names, portions, allergens ("يحتوي على الكاجو" / "contains cashews"), ETA
  - Store in notifications table (DynamoDB or JSON file) with timestamp
  - Return: {notification_id, delivered_to, language, sent_at}
- Call after dispatch_driver confirms route
- UI can read notification log to show sent messages

**Accept Criteria**:
- REC-01 gets Arabic message with "يحتوي على: الكاجو" (Tray A cashews)
- REC-02 gets message with "no added salt" confirmation (Tray B)
- REC-03 gets message with vegetarian confirmation (Tray C)
- All 3 notifications logged and readable by UI

---

### R4: Photo Classification (LOWEST PRIORITY)
**User Need**: Upload photo of 4 trays → agent identifies food types, allergens, portions.

**Requirements**:
- Extend agent to accept `image_data` in payload (base64 or S3 URI)
- Use Bedrock vision model (Claude with vision or Titan) to analyze
- Output structured: [{tray_label, food_type, estimated_portions, visible_ingredients, dietary_guess}]
- Fallback: If image parsing fails or not provided, accept typed JSON input
- Confirmation turn required before dispatch (user verifies "no added salt" claims)

**Accept Criteria**:
- Given photo of 4 trays, agent outputs: Tray A (chicken dish, ~25 portions, contains nuts)
- Typed fallback works: `{"trays": [{"id":"A", "food":"biryani", ...}]}`
- Nothing dispatches without user confirmation

**SKIP IF TIME CONSTRAINED** - typed input is acceptable for hackathon demo.

---

### R5: Web UI (60-min timebox)
**User Need**: Mobile-first interface for Samir to complete journey in browser (no login).

**Requirements**:
- Tech: React/Next.js or static HTML+JS, deployed to S3+CloudFront or localhost
- Pages/views:
  1. **Capture**: Text input (photo upload optional), "Analyze" button
  2. **Confirm**: Show identified trays with allergen warnings, "Confirm" button
  3. **Discover**: Map showing 3 recipients with distances (use static map image or Leaflet)
  4. **Plan**: Table of tray→recipient matches, shelf-life countdown timers, refused items highlighted red
  5. **Dispatch**: "Dispatch Driver" button, "Simulate Decline" button, driver assignment result
  6. **Notify**: List of sent notifications (read from notification log)
  7. **Arrival**: Checkboxes for recipient confirmations (call confirm_delivery)
  8. **Impact**: Dashboard showing 50 meals, 125kg CO2, 150 cost, 50,000L water, "12 refused"
- Arabic/English toggle, RTL layout for Arabic
- Mobile responsive (test on 375px viewport)
- Call AgentCore runtime via API Gateway or direct Lambda invoke (requires CORS setup)

**Accept Criteria**:
- End-to-end flow from capture to impact in <2 minutes of clicks
- Arabic text renders correctly with RTL
- Countdown timers show remaining safe window (e.g., "1h 15m remaining")
- Impact numbers match KB formulas (labeled "workshop assumptions")

**SIMPLIFY IF TIME CONSTRAINED**: Skip photo upload, use pre-filled tray data, mock API responses.

---

## DEPENDENCIES & CONSTRAINTS

**Must NOT change**:
- workshop-wastenot-recipients table schema or data
- Knowledge base documents
- Existing tool signatures (can add new tools, can't break old ones)
- Model ID or runtime config

**Must create NEW resources**:
- Notifications table/file (separate from workshop tables)
- Check tokens store (in-memory or DynamoDB)
- UI assets (S3 or local)

**Testing order**:
1. WP1 (safety) - test with agentcore invoke + 4 trays JSON
2. WP2 (multi-tray) - test dispatch with 3 stops
3. WP3 (notify) - check notification log
4. WP5 (UI) - manual browser test
5. WP4 (photo) - if time allows

**Rollback plan**:
- Keep backup of original handler.py
- If safety gate breaks existing tools, revert and simplify
- If UI doesn't finish, demo via CLI invoke

---

## OPEN QUESTIONS FOR TEAM APPROVAL

1. **Notification storage**: DynamoDB table (requires IAM update) or JSON file in /tmp (simpler, lost on redeploy)?
   - Recommendation: JSON file for speed, label as "prototype storage"

2. **Photo classification**: Invest 20min or skip entirely?
   - Recommendation: Skip if behind schedule, typed input is acceptable

3. **UI deployment**: S3+CloudFront (requires setup) or run localhost:3000?
   - Recommendation: Localhost for demo, S3 if time permits

4. **Driver decline simulation**: Button in UI or CLI command?
   - Recommendation: UI button (better demo), CLI fallback

5. **Arabic translations**: Use Google Translate or native speaker?
   - Recommendation: Google Translate OK for hackathon, label as "machine translated"

---

## SUCCESS METRICS (from scoring rubric)

**Customer Impact (30%)**:
- Named persona: Samir Haddad ✓
- Real problem: Phone tag, waste guilt, speed ✓
- Measurable: <2min from surplus to dispatch, 0 unsafe deliveries ✓

**Technical Execution (25%)**:
- Runs end-to-end ✓
- Agent orchestrates: check → match → dispatch → notify → confirm (5-6 tool calls)
- Safety enforcement in Lambda code ✓

**Innovation (20%)**:
- KB-driven safety gate with token validation
- Multi-stop route optimization
- Bilingual notifications with allergen disclosure

**Demo Quality (15%)**:
- "Wow" moment: Tray D auto-refused with KB reason
- Honest: Label what's simulated (driver decline, notifications)

**Regional Relevance (10%)**:
- Arabic UI with RTL ✓
- Allergen disclosure (tree nuts concern) ✓
- Local process: manual calls → automated dispatch

---

## AWAITING TEAM APPROVAL TO PROCEED WITH IMPLEMENTATION

**Estimated timeline if approved**:
- WP1 Safety Gate: 45min
- WP2 Multi-Tray: 30min  
- WP3 Notify: 20min
- WP5 UI: 60min (or simplify to 40min)
- Testing: 20min
- Total: 175min (~3hrs) with 5min buffer

**Proceed to implementation? Y/N**
