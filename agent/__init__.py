
import os

# ONNX Runtime (wake word, speech detection) reports usage to Microsoft unless
# told not to. Set before anything imports it.
os.environ.setdefault("ORT_DISABLE_TELEMETRY", "1")
