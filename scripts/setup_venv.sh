#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

PYTHON_BIN="${PYTHON_BIN:-python3}"
VENV_DIR="${VENV_DIR:-.venv}"

echo "Creating local virtual environment in: $ROOT_DIR/$VENV_DIR"
"$PYTHON_BIN" -m venv "$VENV_DIR"

# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"

python -m pip install --upgrade pip
python -m pip install -e .

echo
echo "Environment is ready."
echo "Run the dashboard with:"
echo "  source $VENV_DIR/bin/activate"
echo "  python main.py"
echo
echo "To rebuild model outputs before serving:"
echo "  python main.py --rebuild"
