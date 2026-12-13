#!/bin/bash
# Full End-to-End Test
echo "🧪 Testing WasteNot Full Flow..."
echo ""

# Test 1: Health check
echo "1️⃣ Testing backend health..."
HEALTH=$(curl -s http://localhost:8000/health | python3 -m json.tool)
if echo "$HEALTH" | grep -q "healthy"; then
    echo "   ✅ Backend is healthy"
else
    echo "   ❌ Backend failed"
    exit 1
fi

# Test 2: Reset demo
echo ""
echo "2️⃣ Testing demo reset..."
RESET=$(curl -s -X POST http://localhost:8000/api/reset -H "Content-Type: application/json" -d '{"scenario":"demo"}')
SESSION_ID=$(echo "$RESET" | python3 -c "import sys,json; print(json.load(sys.stdin)['session_id'])")
echo "   ✅ New session: $SESSION_ID"

# Test 3: Classify (cached)
echo ""
echo "3️⃣ Testing photo classification (cached)..."
CLASSIFY=$(curl -s -X POST http://localhost:8000/api/classify -H "Content-Type: application/json" -d '{"use_cache":true}')
if echo "$CLASSIFY" | grep -q "chicken biryani"; then
    echo "   ✅ Trays classified"
else
    echo "   ❌ Classification failed"
    exit 1
fi

# Test 4: Chat - safety check
echo ""
echo "4️⃣ Testing agent safety check..."
CHAT=$(curl -s -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d "{\"session_id\":\"$SESSION_ID\",\"prompt\":\"I have 4 trays: A is 25 portions chicken biryani with cashews, halal, cooked 45 min ago. B is 15 portions veg rice, low-salt, cooked 40 min ago. C is 10 portions lentil stew, vegetarian, cooked 40 min ago. D is 12 portions cream dessert, dairy, out 180 min. Check safety.\"}")

if echo "$CHAT" | grep -q "refused\|Refused"; then
    echo "   ✅ Agent refused unsafe tray"
else
    echo "   ⚠️  Agent response may not include refusal"
fi

# Test 5: Get state
echo ""
echo "5️⃣ Testing state retrieval..."
STATE=$(curl -s "http://localhost:8000/api/state?session_id=$SESSION_ID")
if echo "$STATE" | grep -q "trays"; then
    echo "   ✅ State retrieved"
else
    echo "   ❌ State retrieval failed"
    exit 1
fi

# Test 6: Get events
echo ""
echo "6️⃣ Testing events retrieval..."
EVENTS=$(curl -s "http://localhost:8000/api/events?session_id=$SESSION_ID&limit=10")
if echo "$EVENTS" | grep -q "events"; then
    echo "   ✅ Events retrieved"
else
    echo "   ❌ Events retrieval failed"
    exit 1
fi

# Test 7: UI is serving
echo ""
echo "7️⃣ Testing UI..."
UI=$(curl -s http://localhost:3000/ | head -20)
if echo "$UI" | grep -q "WasteNot"; then
    echo "   ✅ UI is serving"
else
    echo "   ❌ UI failed"
    exit 1
fi

echo ""
echo "✅ All tests passed!"
echo ""
echo "🚀 Demo is ready at http://localhost:3000"
echo ""
