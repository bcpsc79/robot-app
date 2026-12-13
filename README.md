# robot-app

Voice-controlled robot: a Raspberry Pi 5 and three boards over USB serial.

    mic/speaker -> agent/ (Pipecat + Gemini Live)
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

## Run
    python3 -m unittest discover -s test/unit -t . -v
    cp .env.example .env            # then fill in
    python3 -m agent.main --fake    # needs requirements.txt installed

## Not done yet
- Dependencies are not installed; the agent and tool server have never run.
- Firmware is unchanged: no board ID, no hand replies, WiFi still on.
- Jaw movement with speech, face recognition.
- Face following needs OpenCV (`sudo apt install python3-opencv`):
  `python3 -m robot.vision --show`
- School knowledge tool.
