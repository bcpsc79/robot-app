#!/bin/sh
# Start the voice agent: ./run.sh [--fake]
cd "$(dirname "$0")" && PYTHONPATH="$PWD/deps" exec ${PYTHON:-python3} -m agent.main "$@"
