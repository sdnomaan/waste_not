#!/bin/bash
# Reset
RESET=$(curl -s -X POST http://localhost:8000/api/reset -H "Content-Type: application/json" -d '{"scenario":"demo"}')
SESSION=$(echo "$RESET" | python3 -c "import sys,json; print(json.load(sys.stdin)['session_id'])")
echo "Session: $SESSION"

# Prompt 1: Confirm
curl -s -X POST http://localhost:8000/api/chat -H "Content-Type: application/json" \
  -d "{\"session_id\":\"$SESSION\",\"prompt\":\"Confirmed. Check safety and match recipients for: A=25 biryani halal 45min, B=15 veg-rice low-salt 40min, C=10 lentil-stew veg 40min, D=12 cream-dessert dairy 180min. Travel times: REC-01=8min, REC-02=10min, REC-03=12min\"}" > /dev/null

sleep 2

# Get events
EVENTS=$(curl -s "http://localhost:8000/api/events?session_id=$SESSION&limit=20")
echo -e "\n=== TOOL CALLS CAPTURED ==="
echo "$EVENTS" | python3 << 'PYEOF'
import sys, json
e = json.load(sys.stdin)
tool_events = [ev for ev in e['events'] if ev['type'] == 'tool_call']
print(f"Tool calls: {len(tool_events)}")
for i, ev in enumerate(tool_events, 1):
    print(f"{i}. {ev['tool']:20} | {ev.get('status', 'N/A'):10} | {ev.get('input_summary', '')[:50]}")
PYEOF
