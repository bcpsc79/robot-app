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

## Face recognition
Put photos in `faces/<Name>/*.jpg`, and what the robot should know about the person
in `faces/<Name>/info.txt`. Check them with `python3 -m robot.faces`.
The agent is told who is in front of the robot whenever that changes.

With `ALLOW_REMEMBER=1` the robot can also learn a face when asked
(`remember_person`) and forget those it learned that way (`forget_person`).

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
