<h1 align="center">robot-app</h1>

<h3 align="center">A voice-controlled humanoid. You talk to it, and it moves.</h3>

<p align="center">
  <a href="https://github.com/bcpsc79/robot-docs">Robot documentation</a> ·
  <a href="https://github.com/bcpsc79/robot-app/issues/new">Report a bug</a> ·
  <a href="CONTRIBUTING.md">Contribute</a>
</p>

---

<p align="center">
  <img src="https://img.shields.io/badge/Raspberry%20Pi-5-A22846?style=flat-square&logo=raspberrypi&logoColor=white" alt="Raspberry Pi 5">
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.11 or newer">
  <img src="https://img.shields.io/badge/Node.js-22%2B-5FA04E?style=flat-square&logo=nodedotjs&logoColor=white" alt="Node.js 22 or newer">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Apache%202.0-brightgreen?style=flat-square" alt="Apache 2.0 License"></a>
  <a href="CONTRIBUTING.md"><img src="https://img.shields.io/badge/PRs-welcome-brightgreen?style=flat-square" alt="PRs welcome"></a>
</p>

---

## Table of Contents

* [Demonstration](#demonstration)
* [Introduction](#introduction)
  * [How the parts connect](#how-the-parts-connect)
  * [Project layout](#project-layout)
  * [Documentation](#documentation)
* [Install](#install)
* [Setup](#setup)
* [Design Philosophy](#design-philosophy)
* [Contributing](#contributing)
* [Roadmap](#roadmap)
* [Security](#security)
* [License](#license)

## Demonstration

The 5 inch chest screen, captured in its demo mode. The words are made up.

| Asleep | Checking the weather |
|:---:|:---:|
| <img src="docs/images/screen-sleep.png" width="400" alt="Sleep screen saying: Say Hey Robot"> | <img src="docs/images/screen-thinking.png" width="400" alt="Screen showing a weather animation and the words Checking the weather"> |
| **Answering in English** | **Answering in Bangla** |
| <img src="docs/images/screen-speaking.png" width="400" alt="An English question and answer about the weather"> | <img src="docs/images/screen-bangla.png" width="400" alt="The same question and answer in Bangla"> |

## Introduction

robot-app runs a humanoid robot built by students of Bogura Cantonment Public
School and College. A Raspberry Pi 5 listens, answers in Bangla or English, and
moves the robot through three microcontroller boards.

### How the parts connect

```mermaid
flowchart LR
    io([Mic and speaker]) <--> agent
    agent <--> gemini([Gemini Live])
    subgraph pi [Raspberry Pi 5]
        agent["agent/<br>Pipecat voice pipeline"]
        robot["robot/<br>owns serial ports and camera"]
        screen["ui/<br>chest screen"]
        agent -- MCP over stdio --> robot
        agent -- WebSocket --> screen
        robot -- camera pictures --> screen
    end
    robot -- USB serial --> face["Face ESP32<br>eyes, jaw"]
    robot -- USB serial --> drive["Drive ESP32<br>motors"]
    face -. WiFi .-> hand["Hand ESP8266<br>5 fingers"]
```

- At start `robot.server` prints one line saying what is on, and what to set for
  what is off.
- The instructions given to the model match the tools it has (`ABILITIES` in
  `agent/main.py`). A new tool that needs words goes there.
- A new body part is a new adapter in `robot/boards.py` and a tool in
  `robot/server.py`.

### Project layout

| Path | What is in it |
|---|---|
| `agent/` | Voice agent |
| `robot/` | Serial links, board protocols, tools, camera, fake boards |
| `ui/` | Chest screen app (Electron, React, Tailwind, ElevenLabs UI) |
| `firmware/` | The three Arduino sketches (WiFi credentials removed from the face sketch) |
| `models/` | Face detection, face recognition and wake word models |
| `test/unit/` | Runs without hardware |
| `test/hardware/` | Talks to the real boards, camera and mic |
| `tools/` | Wake word training |
| `deploy/` | Service file for auto-start |
| `vendor/` | Upstream clones, not committed; commits listed in `vendor.lock` |

### Documentation

Each feature is explained in the [guide](docs/guide.md):

* [Sleep mode and "Hey Robot"](docs/guide.md#sleep-mode-and-hey-robot)
* [Chest screen](docs/guide.md#chest-screen)
* [Face following and recognition](docs/guide.md#face-following-and-recognition)
* ["What do you see?"](docs/guide.md#what-do-you-see)
* [School records, web search, weather and news](docs/guide.md#school-records-web-search-weather-and-news)
* [Sessions and history](docs/guide.md#sessions-and-history)

The robot itself (mechanics, electronics, team) is documented in
[robot-docs](https://github.com/bcpsc79/robot-docs).

## Install

You need Python 3.11 or newer, and Node.js 22 or newer for the chest screen.
On the Pi, also:

```bash
sudo apt install portaudio19-dev python3-opencv
```

Then:

```bash
git clone https://github.com/bcpsc79/robot-app.git
cd robot-app

# fetch the upstream sources at their pinned commits
grep -v '^#' vendor.lock | while read -r name url commit; do
  git clone "$url" "vendor/$name" && git -C "vendor/$name" checkout "$commit"
done

./install.sh          # installs into deps/, no virtual environment
```

On Windows use Git Bash, and set `PYTHON="py -3.13"` for `install.sh` and `run.sh`.

## Setup

```bash
cp .env.example .env  # then add GOOGLE_API_KEY and the board ports
./run.sh --fake       # stand-in boards, safe without a robot
./run.sh              # the real robot
```

`--fake` replaces the boards only. A camera, if there is one, is still used.
Never commit `.env`.

Run the tests anywhere, with no hardware:

```bash
python3 -m unittest discover -s test/unit -t . -v
```

### Keys

| Key in `.env` | Turns on | Required |
|---|---|:---:|
| `GOOGLE_API_KEY` | The voice itself | Yes |
| `FIRECRAWL_API_KEY` | Web search | No |
| `OPENWEATHERMAP_API_KEY` | Weather | No |
| `NEWSDATA_IO_API_KEY` | News | No |

### Voice chain

Set in `.env`: `STT_PROVIDER`, `LLM_PROVIDER`, `TTS_PROVIDER` and their `_MODEL`,
`_VOICE`, `_OPTIONS` and `_ARGS`. The default is speech to speech with Gemini
Live; separate stages are shown in `.env.example` too. Any other Pipecat service
works as `package.module:ClassName` with its key in `<STAGE>_API_KEY`.

> [!IMPORTANT]
> Tell people the robot records what they say. Gemini's free tier lets Google use
> what is sent, so check its terms before students under 18 talk to the robot.

## Design Philosophy

**One owner for the hardware.** Only `robot/` opens serial ports and the camera.
Everything else asks it through tools.

**Parts can be swapped.** Each voice stage is picked in `.env`, without code
changes.

**Off until tested or allowed.** Driving, sleep mode, saving faces and sending
pictures are all off by default.

**Built on open source.** Pipecat, the Model Context Protocol and others, pinned
in `vendor.lock`.

## Contributing

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) for how to set
up, test and open a pull request. For a bug or an idea,
[open an issue](https://github.com/bcpsc79/robot-app/issues/new). Please also read
the [Code of Conduct](CODE_OF_CONDUCT.md).

### Top contributors

<a href="https://github.com/bcpsc79/robot-app/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=bcpsc79/robot-app" alt="Top contributors">
</a>

### The robot's team

The people who built the robot itself, from
[robot-docs](https://github.com/bcpsc79/robot-docs):

| Name | Role |
|---|---|
| Raiyan Bin Rashid | Software lead and AI system |
| Jotirmoy Bhowmik | Software and system integration |
| Farsad E Hossain | Hardware architecture, 3D design, mechanical preparation |
| Naif Bin Nasim | Hardware and power distribution |
| Fairuz Lubna Karim | Visual design and presentation |
| Nahin Rahman | Hardware support |

## Roadmap

| Part | Status |
|---|---|
| Eyes, face following | Working on the robot |
| Hand gestures | Working on the robot |
| Jaw | **Not moving**, although commands are accepted |
| Voice agent | Tried with test audio and stand-in boards; not with a mic or on the Pi |
| Chest screen | Run on Windows; not on the Pi |
| Face recognition, sleep mode | Not tried on the robot |
| Drive board | Never tested |

## Security

If you find a security problem, please do not open a public issue. Tell a
maintainer privately, as described in [SECURITY.md](SECURITY.md). Never put API keys, WiFi passwords or photos of faces in an
issue or a pull request.

## License

robot-app is published under the [Apache 2.0 license](LICENSE). Parts from others
keep their own terms, listed in [NOTICE](NOTICE):

| Part | Terms |
|---|---|
| `ui/src/components/ui/` | [MIT](ui/src/components/ui/LICENSE.elevenlabs-ui.md) |
| `ui/src/assets/animations/` | [See the licence file](ui/src/assets/animations/LICENSE.md); `news.gif` is not covered |
| Face models | [YuNet](models/LICENSE.yunet), [SFace](models/LICENSE.sface) |
| Wake word models | From, or trained with, [openWakeWord](https://github.com/dscripka/openWakeWord) and its data; check their terms before commercial use |
