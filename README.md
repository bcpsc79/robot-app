# robot-app

Voice-controlled robot: a Raspberry Pi 5 and three boards over USB serial.

    mic/speaker -> agent/ (Pipecat: speech to text -> LLM -> voice)
                      | MCP
                   robot/  (owns all serial ports)
                      |-- face board   eyes, jaw
                      |-- hand board   fingers
                      `-- drive board  motors

## Layout
- `agent/` voice agent
- `robot/` serial links, board protocols, tools, fake boards
- `firmware/` the three sketches (WiFi credentials removed from the face sketch)
- `test/unit/` runs without hardware; `test/hardware/` talks to the real boards
- `vendor/` upstream clones, not committed; commits listed in `vendor.lock`

## Voice chain
Set in `.env`: `STT_PROVIDER`, `LLM_PROVIDER`, `TTS_PROVIDER` and their `_MODEL`,
`_VOICE`, `_OPTIONS` and `_ARGS`. The default in `.env.example` is speech to
speech with Gemini Live; separate stages are shown there too. Any other Pipecat
service works as `package.module:ClassName` with its key in `<STAGE>_API_KEY`.

## Run
    python3 -m unittest discover -s test/unit -t . -v
    ./install.sh                    # Python 3.11+, needs vendor/ clones
    cp .env.example .env            # then add the API keys
    ./run.sh --fake                 # stand-in boards

## Chest screen
`ui/` is an Electron app (React, Tailwind, ElevenLabs UI) for the 5 inch 800x480
HDMI screen. `agent/screen.py` tells it what the robot is doing over a local
WebSocket; `robot/preview.py` gives it the camera. It never opens the microphone
or camera itself. Needs Node.js 22 or newer.

    cd ui && npm ci && npm run build    # once, and after changing the screen
    npm run demo                        # no robot needed; keys 1 to 9 and 0 pick a screen
    npm run check                       # contrast of the theme colours

To see face saving with a real camera (after the build), from the top folder:

    PYTHONPATH=deps python3 -m test.hardware.screen
    $env:PYTHONPATH="deps"; py -3.13 -m test.hardware.screen      # PowerShell

With `SCREEN=1` `./run.sh` opens it. On Linux it is fullscreen and locked
(`Ctrl+Q` closes, `F11` leaves fullscreen); set `SCREEN_KIOSK` to force either.
Colours, type and size: `ui/src/theme.css`. Words: `ui/src/strings.ts`. Timings:
`ui/src/config.ts`. `ui/src/components/ui/` is copied unchanged from
github.com/elevenlabs/ui (commit ab51fc7, MIT); do not edit it. Animations are
from LottieFiles; sources and licence: `ui/src/assets/animations/LICENSE.md`.

## Sleep mode
Off until `models/hey_robot.onnx` exists (not committed yet); then set
`SLEEP_MODE=1`. The robot starts asleep: the microphone goes only to the wake word, on the Pi,
and there is no Gemini session. "Hey Robot" opens one; it says "Yes?", or answers
straight away if you went on talking. It sleeps after `SLEEP_AFTER_SECONDS` of
quiet, or when told to go to sleep.

    PYTHONPATH=deps python3 -m test.hardware.wake    # count wake words on the mic

`models/hey_robot.onnx` is made from computer voices by `tools/train_wake.py`.
To make it, on a PC with about 2 GB free, put in one folder:

    voices/  en_US-libritts_r-medium and en_GB-vctk-medium (.onnx and .onnx.json)
             from https://huggingface.co/rhasspy/piper-voices/tree/main/en
    data/    from https://huggingface.co/datasets/davidscripka/openwakeword_features
             val.npy = validation_set_features.npy
             acav_part.npy = the first 1.3 GB of openwakeword_features_ACAV100M_2000_hrs_16bit.npy

then `pip install piper-tts onnx torch` and `python3 tools/train_wake.py FOLDER`.
The ACAV100M sounds are licensed CC BY-NC-SA 4.0: not for commercial use.

## How the parts connect
- At start `robot.server` prints one line saying what is on, and what to set for
  what is off.
- `--fake` replaces the boards only. A camera, if there is one, is still used.
- The instructions given to the model match the tools it has (`ABILITIES` in
  `agent/main.py`). A new tool that needs words goes there.
- `look` and `look_around` hold the eyes for a few seconds; then they follow faces
  again. `follow_faces` stops or starts that for good.
- With no pictures arriving the robot is told the camera is off, not that nobody
  is there.
- While `see` runs, and a little after, the chest screen shows the camera.
- Without sleep mode, a newly arrived visitor starts a new history file.

## Sessions and history
What is said is saved as text, one file per session, in `data/sessions/*.jsonl`
(not committed). No audio is kept. Files older than `HISTORY_DAYS` are deleted;
`HISTORY=0` saves nothing. Tell people the robot records what they say.

With sleep mode on, the next wake goes on with the same session (the model gets
its last 10 lines) only if the robot slept because of chatter or a lost
connection, less than `HISTORY_KEEP_MINUTES` ago, and the camera does not see a
different known person. After silence or "go to sleep" it starts a new one.

## Face recognition
Put photos in `faces/<Name>/*.jpg`, and what the robot should know about the person
in `faces/<Name>/info.txt`. Check them with `python3 -m robot.faces`.
The agent is told who is in front of the robot whenever that changes.

With `ALLOW_REMEMBER=1` the robot can also learn a face when asked
(`remember_person`), correct the name (`rename_person`) and forget those it
learned that way (`forget_person`). `show_name` puts a name on the chest screen
to check its spelling first. Saving takes about 10 seconds.

## What do you see?
With `ALLOW_SEE=1` people can ask the robot to look: "what am I holding?", "how do
I look?". Only then is one camera picture sent to Google (`robot/see.py`); it is
not saved on the robot. Gemini's free tier lets Google use what is sent.

    python3 -m robot.see photo.jpg "what is this?"

## School records and web search
    python3 -m robot.school --build     # needs gh; writes data/school.json
    python3 -m robot.school principal   # try a search

`data/` is not committed: copy `data/school.json` to the Pi by hand. With
`FIRECRAWL_API_KEY` in `.env` the robot can also search the web.

## Weather and news
With `OPENWEATHERMAP_API_KEY` the robot tells the weather (Bogura unless another
place is named). With `NEWSDATA_IO_API_KEY` it reads Bangladesh or international
news by category or topic. The free news plan allows 200 calls a day, and its news
is 12 hours late.

    python3 -m robot.weather Dhaka
    python3 -m robot.news international sports

## Not done yet
- The agent has not been tried with a microphone, or on the Pi.
- Firmware is unchanged: no board ID, no hand replies, WiFi still on.
- Jaw movement with speech.
- Face following needs OpenCV (`sudo apt install python3-opencv`):
  `python3 -m robot.vision --show`
