#!/bin/bash
echo "Starting CadastreAI Decoupled Architecture..."

# Start FastAPI backend
echo "Starting FastAPI on port 8000..."
.venv/bin/uvicorn api.main:app --host 0.0.0.0 --port 8000 &
API_PID=$!

# Start Next.js frontend
echo "Starting Next.js Frontend on port 3000..."
cd frontend
npm run dev &
FRONTEND_PID=$!

# Handle shutdown
trap "echo 'Shutting down...'; kill $API_PID; kill $FRONTEND_PID; exit" SIGINT SIGTERM

# Wait for both processes
wait
