#!/bin/bash
# WasteNot Demo Startup Script
# Starts backend and UI servers for hackathon demo

set -e

echo "🚀 Starting WasteNot Demo..."
echo ""

# Kill existing processes on ports 8000 and 3000
echo "🔄 Cleaning up existing processes..."
lsof -ti:8000 | xargs kill -9 2>/dev/null || true
lsof -ti:3000 | xargs kill -9 2>/dev/null || true
sleep 1

# Start backend
echo "🖥️  Starting backend server on http://localhost:8000..."
cd backend
nohup python3 server.py > backend.log 2>&1 &
BACKEND_PID=$!
echo "   Backend PID: $BACKEND_PID"
cd ..

# Wait for backend to start
echo "⏳ Waiting for backend to initialize..."
sleep 3

# Check backend health
if curl -s http://localhost:8000/health | grep -q "healthy"; then
    echo "✅ Backend is healthy"
else
    echo "❌ Backend failed to start"
    exit 1
fi

# Start UI
echo "🌐 Starting UI server on http://localhost:3000..."
cd ui
nohup python3 -m http.server 3000 > ui.log 2>&1 &
UI_PID=$!
echo "   UI PID: $UI_PID"
cd ..

# Wait for UI to start
sleep 2

# Check UI
if curl -s http://localhost:3000/ | grep -q "WasteNot"; then
    echo "✅ UI is serving"
else
    echo "❌ UI failed to start"
    exit 1
fi

echo ""
echo "✅ Demo is ready!"
echo ""
echo "📊 URLs:"
echo "   UI:       http://localhost:3000"
echo "   API:      http://localhost:8000"
echo "   API Docs: http://localhost:8000/docs"
echo ""
echo "📝 Quick Test:"
echo "   1. Open http://localhost:3000 in your browser"
echo "   2. Click 'Reset Demo (Tray A-D)' button"
echo "   3. Follow Samir's 8-stage journey"
echo ""
echo "🛑 To stop:"
echo "   kill $BACKEND_PID $UI_PID"
echo "   Or run: lsof -ti:8000,3000 | xargs kill -9"
echo ""
echo "📖 Full demo guide: DEMO_GUIDE.md"
echo ""
