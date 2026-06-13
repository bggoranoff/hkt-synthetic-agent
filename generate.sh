#!/bin/bash
set -e

COUNT=${1:-50}
MODE=${2:-realistic}

echo "=== ShopFlow Trace Generator ==="
echo "Mode: $MODE | Count: $COUNT"
echo ""

echo "Step 1/3: Generating traces..."
python -m src.generate --mode "$MODE" --count "$COUNT" --output traces/

echo ""
echo "Step 2/3: Running evaluations..."
python -m src.evaluate --traces traces/ --output evals/

echo ""
echo "Step 3/3: Bundling for export..."
python -m src.export --traces traces/ --evals evals/ --output bundle.zip

echo ""
echo "=== Done ==="
echo "Upload bundle.zip to the trace-analysis platform."
