# Handoff: where the work stands (14 December 2026)

Read this first, then `README.md`.

## Goal
A voice-controlled humanoid: you talk to it and it moves. A Raspberry Pi 5 runs
everything and controls three boards over serial, using the team's own Arduino
sketches. It must be solid and scalable. Built from established open-source
projects rather than the team's earlier Pi code.
Background: https://github.com/bcpsc79/robot-docs

## How to work on this repo
- No venv.
- No Claude co-author or attribution lines in commits.
- The Pi is the production robot. Leave other folders on it alone.
- When testing hardware with someone watching, say each move, then do it.

## Architecture
    mic/speaker -> agent/ (Pipecat + Gemini Live)
                      | MCP over stdio
                   robot/  (one process owns all serial ports and the camera)
                      |-- face ESP32    eyes, jaw
                      |     `-- WiFi --> hand ESP8266 (5 fingers)
                      `-- drive ESP32   motors (disabled by default)

New body part = new adapter in `robot/boards.py` and a tool in `robot/server.py`.

## State
| Part | State |
|---|---|
| Face board (USB) | Works. Eyes confirmed moving by a person |
| Hand | Commands accepted via the face board's WiFi; fingers and gestures confirmed. Not seen on USB |
| Jaw | Works. Confirmed moving by a person (14 December) |
| Face following | Works on the Pi. Direction and middle calibrated |
| Face recognition | Tested with one photo fed as camera frames. **Not tried on the robot** |
| Remember / forget a face | Unit tests, and real OpenCV with still photos on Windows. **Not tried on the robot** |
| School and web search | Text test against Gemini Live. **Not tried by voice** |
| Weather and news | Real APIs, and by text against Gemini Live in Bangla and English. **Not tried by voice** |
| Sleep mode, "Hey Robot" | Unit tests only. **No `models/hey_robot.onnx` yet; not run against Gemini, a mic or the Pi** |
| Chest screen (`ui/`) | Run on Windows with a real Pipecat pipeline, made-up speech and camera picture. **Not tried with Gemini, on the Pi or on the 5 inch display** |
| Movement demo, handshake | `show_movements` run on the robot. **The new instructions are not tried on Gemini**; handshake not yet confirmed by a person |
| Chewing while speaking | `robot/chew.py`, `agent/mouth.py`. Unit test only; **not yet seen on the robot** |
| Drive board | Was disconnected. Never tested |
| Voice agent | Real keys, test audio, stand-in boards: tools work in Bangla and English. **Not tried with a mic or on the Pi** |

## On the robot
- Face board: `/dev/serial/by-id/usb-1a86_USB_Single_Serial_5AC9002383-if00`
- Camera: Logitech C110, 640x480, also the only microphone. It is fixed; only
  the eyes move.
- Audio out: only HDMI was found. VLC was playing through it.
- Installed with apt: `python3-opencv` (`python3-serial` was reinstalled to
  repair a corrupted cache file).
- `.env` is not committed. Copy `.env.example` and set `FACE_PORT`.
- Eye calibration: `INVERT_EYES=1`, `EYE_GAIN=1.8`, `CAMERA_CENTER=0.52` (15 December).
  Recalibrate if the camera moves: `python3 -m test.hardware.snapshot`.

## Run
    python3 -m unittest discover -s test/unit -t .   # anywhere, no hardware
    python3 -m robot.vision                          # face following (Pi)
    python3 -u -m test.hardware.bridge               # hold the face port open
    python3 -m test.hardware.bridge HAND:peace       # send one command

Only one program at a time can use the face board or the camera. A browser tab
using the webcam blocks face following.

## Production
`./start.sh` (see README): prepares only what changed, checks, then
`deploy/supervise.py` keeps the agent running. Versions: `requirements.lock`.
Tested with a stand-in model. Autostart is on (`~/.config/autostart/robot.desktop`,
desktop logs in by itself); **not yet checked through a reboot**.

The Pi runs with `SLEEP_MODE=1` and `ALLOW_REMEMBER=1` (15 December; not yet tried by voice). Asleep, nothing goes to Google (traced with
strace). `agent/__init__.py` turns off ONNX Runtime's reports to Microsoft.
Waking continues the earlier talk only for the same face (`Visitors` in
`robot/presence.py`); tested with photos as camera frames.

## Sleep mode
Off by default (`SLEEP_MODE=0`) until `models/hey_robot.onnx` is trained and tested. `agent/sleep.py` holds the states, `agent/gate.py` sits
after the microphone, `agent/live.py` opens and closes the Gemini session. Each
wake is a new conversation. Wake word: openWakeWord on onnxruntime
(`install.sh` adds it with `--no-deps`); retrain with `tools/train_wake.py`
(see `docs/guide.md`). Tune `WAKE_SENSITIVITY` on the real mic with
`python3 -m test.hardware.wake`. Vosk is the backup if it works badly. No noise
cleaning yet: add it only if real tests show a need.

## How the parts connect
See README. `--fake` = stand-in boards, real camera. Model instructions are built
from the tools present. Unit tests and a laptop camera check only for these; not
tried on the Pi, by voice or against Gemini.

## History
`agent/history.py` (files and the keep-or-new rule), `agent/record.py` (reads the
pipeline). See `docs/guide.md`. **Unit tests only: not run against Gemini.** Ask before any
test that calls Gemini with the team's key.

## Chest screen
See `docs/guide.md`. `agent/screen.py` (hub and launcher), `agent/screen_state.py`,
`robot/preview.py` (camera, port 8766), `ui/` (Electron). The sleep screen only
shows with `SLEEP_MODE=1`. To check on the Pi: Node.js version, Electron starts,
CPU with voice and camera together, and whether plugging in the HDMI screen moves
the sound output. Production runs with `./start.sh`.

## Face recognition
Photos go in `faces/<Name>/*.jpg` (not committed; copy to the Pi by hand).
`faces/<Name>/*.txt` is sent to the model with the name.
`python3 -m robot.faces` checks them. `robot.server` names people, and
`agent/camera.py` sends the model a silent `[Camera]` note when they change.
Accepted by `gemini-4-live` in a text test. `FACE_MATCH` sets strictness.
`models/face_recognition_sface_2021dec.onnx` (37 MB) is needed.

`ALLOW_REMEMBER=1` turns on `remember_person` / `rename_person` / `forget_person`
(off by default), and `show_name` when `SCREEN=1`.
`school_search` needs `data/school.json` (`python3 -m robot.school --build`, or
copy it to the Pi). `web_search` needs `FIRECRAWL_API_KEY`.
`get_weather` needs `OPENWEATHERMAP_API_KEY` (no place = Bogura). `get_news` needs
`NEWSDATA_IO_API_KEY`; free plan: 200 calls a day, 30 in 15 minutes, news 12 hours
late.

## Known problems
1. **USB over-current** occurred once on all ports while plugging in, and the
   face board later reconnected by itself. Cause unknown; check servo power.
2. `--show` (live window) hangs when started from Claude's shell.
3. Opening the face port restarts the board; allow about 10 s.
4. The face sketch blocks up to 2 s while it cannot reach the hand.
5. The hand sketch sends no serial replies; thumbs down equals fist.

## Next: voice agent
Needs Python 3.11 or newer. Each stage is chosen in `.env` (`agent/providers.py`).
Default is speech to speech with `gemini-4-live`; first sound about 1.5 to 2 s
after speech ends, up to 6 s on the first turn.

1. Restore `vendor/` if missing: clone each repo in `vendor.lock` at its commit.
2. `./install.sh`. Installs into `deps/`. On Windows use Git Bash and
   `PYTHON="py -3.13"` for this and for `run.sh`. Not yet run on the Pi.
3. Put `GOOGLE_API_KEY` in `.env`. Never commit it. A `GOOGLE_API_KEY` already in
   the shell overrides `.env` (the Windows laptop has an invalid one).
4. `./run.sh --fake` first, then `./run.sh`.
5. Check by ear: Bangla voice, delay, and that the robot does not hear itself.

The microphone is ignored while the robot speaks (`MUTE_WHILE_SPEAKING`), so it
cannot be interrupted. The Cartesia free credits are used up. Gemini's free tier
lets Google use the conversations, and its terms should be checked for use with
under-18s before students talk to it.

## Later
- Update face and hand sketches: board ID, hand replies, hand over USB without
  WiFi, less debug output. Needs an Arduino upload tool.
- Drive testing with the wheels off the ground.
- Turn on auto-start (`./start.sh autostart on`) once a real conversation has
  been tried, then check it after a reboot.

## Fixed 15 December: lost chat on wake, false names (unit tests only; **not yet tried on the robot**)
1. **Chat lost on wake.** Some wakes did continue (several sessions have two or more
   `sleep` lines), others did not. When the camera had not yet named the nearest
   face at the moment of waking, `closest_visitor` was empty, nothing matched, and a
   new `Session` started. Now `earlier()` uses `agent/camera.py: wait_for_visitor`,
   which waits up to 3 s for the camera to make the person out. If the room is empty
   or the face is not made out in 3 s, the chat is still new. Check by ear.
2. **False names.** On the team's 30 photos, other people reach 0.361 and the same
   person stays above 0.506, so `FACE_MATCH` is now 0.45 (SFace default 0.363; set in
   `.env` too), the best person must beat all others by `MARGIN` 0.05
   (`FaceBank.match`), and a name needs 3 of the last 5 results (`Presence.record`).
   The prompt says to name only the "Closest" person and never to know someone from
   earlier talk. Live camera frames are noisier than photos: if real people turn
   "unknown", lower `FACE_MATCH` to about 0.40; if wrong names remain, raise it.
Restart the agent for these to take effect.
