#!/usr/bin/env bash
# Install the detective game on Ubuntu.
#   ./install.sh            game only (plays with topic buttons, no language model)
#   ./install.sh --model    also install Ollama if missing and download the language model
set -euo pipefail
cd "$(dirname "$0")"
MODEL="${DETECTIVE_LLM_MODEL:-qwen3.5:9b}"

command -v python3 >/dev/null || { echo "python3 is missing: sudo apt install python3"; exit 1; }
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' || { echo "Python 3.8 or newer is needed"; exit 1; }
echo "Python: $(python3 --version)"

if [ "${1:-}" = "--model" ]; then
  if ! command -v ollama >/dev/null; then
    echo "Installing Ollama with its official script (asks for your sudo password) ..."
    curl -fsSL https://ollama.com/install.sh | sh
  fi
  echo "Downloading the model $MODEL (several GB) ..."
  ollama pull "$MODEL"
fi

echo "Running the checks ..."
bash tests/run_tests.sh
echo
echo "Installed. Start the game with:  ./run.sh"
