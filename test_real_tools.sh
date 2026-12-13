#!/bin/bash
echo "Testing Real Tool Call Tracking"
echo "================================"

# Reset and get new session
RESET=$(curl -s -X POST http://localhost:8000/api/reset -H "Content-Type: application/json" -d '{"scenario":"demo"}')
SESSION=$(echo "$RESET" | python3 -c "import sys,json; print(json.load(sys.stdin)['session_id'])")
echo "Session: $SESSION"

# Send a prompt that will trigger tool calls
echo -e "\nSending prompt to agent..."
CHAT=$(curl -s -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d "{\"session_id\":\"$SESSION\",\"prompt\":\"I have 4 trays: A is 25 portions chicken biryani with cashews, halal, cooked 45 min ago. B is 15 portions veg rice, low-salt, cooked 40 min ago. C is 10 portions lentil stew, vegetarian, cooked 40 min ago. D is 12 portions cream dessert, dairy, out 180 min. Please check safety, find matches within 10km, and show the plan.\"}")

echo "Agent responded (truncated):"
echo "$CHAT" | python3 -c "import sys,json; r=json.load(sys.stdin); print(r['response'][:200])"

echo -e "\nTool calls returned by agent:"
echo "$CHAT" | python3 -c "import sys,json; r=json.load(sys.stdin); print(f\"Count: {len(r.get('tool_calls', []))}\"); [print(f\"  - {tc.get('tool')}: {tc.get('status')}\") for tc in r.get('tool_calls', [])]"

# Get events from backend
sleep 1
echo -e "\nEvents stored in backend:"
EVENTS=$(curl -s "http://localhost:8000/api/events?session_id=$SESSION&limit=10")
echo "$EVENTS" | python3 -c "import sys,json; e=json.load(sys.stdin); print(f\"Total events: {e['total']}\"); [print(f\"  {ev['type']:12} | {ev.get('tool', 'N/A'):20} | {ev.get('input_summary', '')[:40]}\") for ev in e['events']]"
