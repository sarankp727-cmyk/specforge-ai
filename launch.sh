#!/bin/bash
cd ~/ai-pc-picker
source venv/bin/activate
fuser -k 8080/tcp 2>/dev/null
uvicorn main:app --port 8080 &
sleep 1.5
xdg-open http://localhost:8080
wait
