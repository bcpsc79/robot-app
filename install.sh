#!/bin/sh
# Installs what is missing or out of date into deps/ and ui/, leaving the system
# Python untouched. A failed install leaves the previous one in place.
# Needs: apt packages portaudio19-dev and python3-opencv (and on the Pi,
# pipewire-alsa), git, and Node.js 22 or newer for the chest screen.
set -e
cd "$(dirname "$0")"
PYTHON="${PYTHON:-python3}"

# A fingerprint of the files and versions an install was made from
stamp() {
    "$PYTHON" -c '
import hashlib, pathlib, sys
h = hashlib.sha256(sys.argv[1].encode())
for name in sys.argv[2:]:
    path = pathlib.Path(name)
    for file in sorted(path.rglob("*")) if path.is_dir() else [path]:
        if file.is_file():
            h.update(file.as_posix().encode() + file.read_bytes().replace(b"\r\n", b"\n"))
print(h.hexdigest())' "$@"
}

version=$("$PYTHON" -c 'import sys; print(sys.version_info[:2])')
want=$(stamp "$version" requirements.txt requirements.lock vendor.lock)
if [ "$(cat deps/.stamp 2>/dev/null)" != "$want" ]; then
    echo "Installing Python packages..."
    # Pipecat is installed from its source, at the commit in vendor.lock
    if [ ! -d vendor/pipecat ]; then
        read -r _ url commit <<END
$(grep '^pipecat ' vendor.lock)
END
        rm -rf vendor/pipecat.new
        git clone --quiet "$url" vendor/pipecat.new
        git -C vendor/pipecat.new checkout --quiet "$commit"
        mv vendor/pipecat.new vendor/pipecat
    fi
    rm -rf deps.new
    SETUPTOOLS_SCM_PRETEND_VERSION=1.18.0 "$PYTHON" -m pip install --break-system-packages \
        --retries 10 --timeout 60 --target deps.new -r requirements.txt -c requirements.lock
    # The wake word. --no-deps: it asks for tflite-runtime, which new Pythons do
    # not have. It runs on onnxruntime here.
    "$PYTHON" -m pip install --break-system-packages \
        --retries 10 --timeout 60 --target deps.new --no-deps openwakeword==0.6.0
    echo "$want" > deps.new/.stamp
    rm -rf deps.old
    if [ -d deps ]; then mv deps deps.old; fi
    mv deps.new deps
    rm -rf deps.old
fi

if ! command -v npm >/dev/null; then
    echo "npm not found: the chest screen is not built"
    exit 0
fi
want=$(stamp "$(node --version)" ui/package.json ui/package-lock.json)
if [ "$(cat ui/node_modules/.stamp 2>/dev/null)" != "$want" ]; then
    echo "Installing screen packages..."
    (cd ui && npm ci)
    echo "$want" > ui/node_modules/.stamp
fi
want=$(stamp "$want" ui/src ui/index.html ui/vite.config.ts ui/tsconfig.json)
if [ "$(cat ui/dist/.stamp 2>/dev/null)" != "$want" ]; then
    echo "Building the screen..."
    (cd ui && npm run build)
    echo "$want" > ui/dist/.stamp
fi
