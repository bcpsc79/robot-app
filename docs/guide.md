# robot-app guide

How each feature works and how to try it. Start with the [README](../README.md).

* [Sleep mode and "Hey Robot"](#sleep-mode-and-hey-robot)
* [Chest screen](#chest-screen)
* [Face following and recognition](#face-following-and-recognition)
* ["What do you see?"](#what-do-you-see)
* [School records, web search, weather and news](#school-records-web-search-weather-and-news)
* [Sessions and history](#sessions-and-history)

## Sleep mode and "Hey Robot"

```mermaid
stateDiagram-v2
    [*] --> Asleep
    Asleep --> Waking: "Hey Robot"
    Waking --> Awake: connected
    Waking --> Asleep: could not connect
    Awake --> Asleep: silence, "go to sleep", or lost connection
```

Off by default. Set `SLEEP_MODE=1` to turn it on. The robot then starts asleep:
the microphone goes only to the wake word, on the Pi, and there is no Gemini
session. "Hey Robot" opens one; it says "Yes?", or answers straight away if you
went on talking. It sleeps after `SLEEP_AFTER_SECONDS` of quiet, after
`SLEEP_UNANSWERED_SECONDS` without replying (in a noisy room), or when told to.

`models/hey_robot.onnx` is included but **not yet tested on a real microphone**.
Tune `WAKE_SENSITIVITY` with:

```bash
PYTHONPATH=deps python3 -m test.hardware.wake    # count wake words on the mic
```

To train it again with `tools/train_wake.py`, on a PC with about 2 GB free, put in
one folder:

```
voices/  en_US-libritts_r-medium and en_GB-vctk-medium (.onnx and .onnx.json)
         from https://huggingface.co/rhasspy/piper-voices/tree/main/en
data/    from https://huggingface.co/datasets/davidscripka/openwakeword_features
         val.npy = validation_set_features.npy
         acav_part.npy = the first 1.3 GB of openwakeword_features_ACAV100M_2000_hrs_16bit.npy
```

then `pip install piper-tts onnx torch` and `python3 tools/train_wake.py FOLDER`.
The ACAV100M sounds are licensed CC BY-NC-SA 4.0: not for commercial use.

## Chest screen

`agent/screen.py` tells the screen what the robot is doing over a local WebSocket;
`robot/preview.py` gives it the camera. It never opens the microphone or camera
itself.

```bash
cd ui && npm ci && npm run build    # once, and after changing the screen
npm run demo                        # no robot needed; keys 1 to 9 and 0 pick a screen
npm run check                       # contrast of the theme colours
```

To see face saving with a real camera (after the build), from the top folder:

```bash
PYTHONPATH=deps python3 -m test.hardware.screen
```

```powershell
$env:PYTHONPATH="deps"; py -3.13 -m test.hardware.screen
```

With `SCREEN=1`, `./run.sh` opens it. On Linux it is fullscreen and locked
(`Ctrl+Q` closes; `F11` leaves fullscreen); set `SCREEN_KIOSK` to force either.
Under `./start.sh`, closing the window (also `Alt+F4`) stops the whole robot, a
crashed screen is opened again, and starting while it runs restarts it.

Colours, type and size: `ui/src/theme.css`. Words: `ui/src/strings.ts`. Timings:
`ui/src/config.ts`. `ui/src/components/ui/` is copied unchanged from
[elevenlabs/ui](https://github.com/elevenlabs/ui) (commit ab51fc7, MIT); do not
edit it.

## Face following and recognition

The eyes follow the person in front. `look` and `look_around` hold them for a few
seconds, then they follow again. `follow_faces` stops or starts that for good.
With no pictures arriving, the robot is told the camera is off, not that nobody is
there.

```bash
python3 -m robot.vision --show
```

For recognition, put photos in `faces/<Name>/*.jpg`, and what the robot should
know about the person in `faces/<Name>/info.txt`. Check them with
`python3 -m robot.faces`. The agent is told who is in front of the robot whenever
that changes. Someone coming or going must hold for 3 seconds, and a change in
only the number of strangers is passed on at most every 15 seconds. `faces/` is not committed.

With `ALLOW_REMEMBER=1` the robot can also learn a face when asked
(`remember_person`), correct the name (`rename_person`) and forget those it
learned that way (`forget_person`). `show_name` puts a name on the chest screen to
check its spelling first. Saving takes about 10 seconds.

## "What do you see?"

With `ALLOW_SEE=1` people can ask the robot to look: "what am I holding?", "how do
I look?". Only then is one camera picture sent to Google (`robot/see.py`); it is
not saved on the robot. While it looks, and a little after, the chest screen shows
the camera.

```bash
python3 -m robot.see photo.jpg "what is this?"
```

## School records, web search, weather and news

```bash
python3 -m robot.school --build     # needs gh; writes data/school.json
python3 -m robot.school principal   # try a search
python3 -m robot.weather Dhaka
python3 -m robot.news international sports
```

`data/` is not committed: copy `data/school.json` to the Pi by hand. Weather is
for Bogura unless another place is named. The free news plan allows 200 calls a
day, and its news is 12 hours late.

## Sessions and history

What is said is saved as text, one file per session, in `data/sessions/*.jsonl`
(not committed). No audio is kept. Files older than `HISTORY_DAYS` are deleted;
`HISTORY=0` saves nothing.

With sleep mode on, waking goes on with a recent session (the model gets its last
10 lines) if the person in front is the one who had it, within
`HISTORY_KEEP_MINUTES`, however the robot went to sleep. Someone else, or nobody
in view, starts a new one. Strangers are told apart by face too: that is held in
memory only, for 30 minutes.
Without sleep mode, a newly arrived visitor starts a new history file.

## Sound on the Pi

Install `pipewire-alsa`. The agent then uses the `pipewire` device, and so the
microphone and speaker chosen on the desktop, whatever `/etc/asound.conf` says.
