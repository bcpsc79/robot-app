#!/bin/sh
# Installs into deps/, leaving the system Python untouched.
# Needs: apt packages portaudio19-dev and python3-opencv, and the clones in vendor/.
set -e
cd "$(dirname "$0")"
SETUPTOOLS_SCM_PRETEND_VERSION=1.18.0 ${PYTHON:-python3} -m pip install --break-system-packages \
    --upgrade --retries 10 --timeout 60 --target deps -r requirements.txt
# The wake word. --no-deps: it asks for tflite-runtime, which new Pythons do not
# have. It runs on onnxruntime here.
${PYTHON:-python3} -m pip install --break-system-packages \
    --upgrade --retries 10 --timeout 60 --target deps --no-deps openwakeword==0.6.0
# The chest screen. Needs Node.js 22 or newer.
if command -v npm >/dev/null; then
    (cd ui && npm ci && npm run build)
else
    echo "npm not found: the chest screen is not built"
fi
