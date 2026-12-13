# Contributing to robot-app

Thank you for helping. You do not need a robot: most of the code runs and is
tested without one.

## Ways to help

- Report a bug: [open an issue](https://github.com/bcpsc79/robot-app/issues/new)
  with what you did, what happened, what you expected, and the error text.
- Suggest a feature in an issue before building it.
- Pick a part from the [roadmap](README.md#roadmap) that is not working or not tried.

## Set up

Follow [Install](README.md#install) and [Setup](README.md#setup), then use
`./run.sh --fake`.

## Make a change

1. Fork the repository.
2. Create a branch: `git checkout -b feature/short-name`
3. Make the change, and add a test in `test/unit/` for new behaviour.
4. Run the tests:

   ```bash
   python3 -m unittest discover -s test/unit -t . -v
   ```

   After changing `ui/`, also run `npm run build` and `npm run check` in `ui/`.
5. Commit with a short message such as `feat: add wave gesture` or
   `fix: retry a lost eye command`.
6. Push and open a pull request. Say what you tested, and on what: unit tests,
   fake boards, or the real robot.

## Where things go

| Change | Place |
|---|---|
| New body part | Adapter in `robot/boards.py` and a tool in `robot/server.py` |
| Words the model needs about a tool | `ABILITIES` in `agent/main.py` |
| Screen colours, words, timings | `ui/src/theme.css`, `strings.ts`, `config.ts` |

Do not edit `ui/src/components/ui/`; it is copied unchanged from upstream.

## Rules

- Never commit `.env`, API keys, WiFi passwords, photos of faces, or anything
  from `data/`.
- Tests must not call paid or limited APIs. Ask before using the team's keys.
- Only one program at a time can use the face board or the camera.
- With hardware, say each move before doing it, and test driving only with the
  wheels off the ground.
