#!/usr/bin/env bash
# AgentGraph demo: build the graph, then ask it connected questions.
set -e
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
[ -x .venv/bin/python ] && PY=.venv/bin/python

$PY -m agentgraph init --force
echo
$PY -m agentgraph stats
echo
$PY -m agentgraph ask "deadlines for AGENTRA"
echo
$PY -m agentgraph ask "what does Agent ID wallet hold"
echo
$PY -m agentgraph ask "path from Agent ID wallet to PancakeSwap"
echo
$PY -m agentgraph ask "projects on Element Market"
echo
$PY -m agentgraph ask "deadlines after 2026-12-01"
