#!/bin/bash
# Seed Neo4j AuraDB with Connaught Place infrastructure data
set -e

cd "$(dirname "${BASH_SOURCE[0]}")"

echo "📦 Installing seed dependencies..."
pip install -q -r requirements.txt

echo "🌱 Running seed script..."
python3 seed_graph.py

echo ""
echo "🔍 Verifying seed results..."
python3 verify.py
