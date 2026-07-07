#!/usr/bin/env bash
set -e

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "========================================"
echo "  Distributed File Storage Cluster"
echo "========================================"
echo ""

echo "[1/4] Starting Master Server on port 5000..."
python master_server.py &
MASTER_PID=$!
sleep 1

echo "[2/4] Starting Storage Node 1 on port 5001..."
python storage_node.py 5001 &
NODE1_PID=$!
sleep 0.8

echo "[3/4] Starting Storage Node 2 on port 5002..."
python storage_node.py 5002 &
NODE2_PID=$!
sleep 0.8

echo "[4/4] Starting Storage Node 3 on port 5003..."
python storage_node.py 5003 &
NODE3_PID=$!
sleep 1

echo ""
echo "========================================"
echo "  Cluster is running!"
echo "========================================"
echo "  Master:     127.0.0.1:5000"
echo "  Node 1:     127.0.0.1:5001"
echo "  Node 2:     127.0.0.1:5002"
echo "  Node 3:     127.0.0.1:5003"
echo "  Streamlit:  http://localhost:8501"
echo ""
echo "Launching Streamlit UI..."
echo ""

streamlit run app.py

# Cleanup on exit
kill $MASTER_PID $NODE1_PID $NODE2_PID $NODE3_PID 2>/dev/null
