# Der Detektiv

A small 2D detective game for the browser. You arrive after a murder, walk through the house, examine things and question four suspects **in your own words**. A language model that runs on your own PC only works out which topic your question is about; every answer and every fact is written in advance in the case file, so the case is always fair and solvable.

The game texts are German. Everything runs locally; nothing is sent to the internet.

## Install (Ubuntu)

```bash
git clone https://github.com/mendeltem/detective-game.git
cd detective-game
./install.sh            # game only
./install.sh --model    # also installs Ollama (if missing) and downloads the language model, about 6.6 GB
./run.sh
```

`run.sh` prints the address (`http://127.0.0.1:8777`) and opens it in the browser. Stop with Ctrl+C.

Needs Python 3.8 or newer. No Python packages, no Node.

## With and without a language model

| | How you ask | Needs |
|---|---|---|
| With model | free text: "Wo waren Sie gestern Abend?" | Ollama (or any OpenAI-compatible server) running on this PC |
| Without model | you pick a topic button | nothing; easier, because the buttons show which topics exist |

The header of the page shows which mode is active. The default model is `qwen3.5:9b` through Ollama, chosen for graphics cards with 8 GB of memory. To use another model or server, copy `config.example.json` to `config.json` and change it, or set `DETECTIVE_LLM_URL` and `DETECTIVE_LLM_MODEL`. `llm_extra` adds fields to every model request, for example to switch a model's thinking mode off if answers are slow.

## How to play

- Arrow keys or WASD: walk. Click: walk there. E: examine a thing or speak to a person. Esc: close.
- Everything you find out lands in the notebook on the right.
- In a conversation you can also lay a notebook entry before the person ("Hinweis vorlegen"). Liars change their story when shown the right entry.
- "Anklage erheben": name culprit, weapon and motive. An accusation only counts with two notebook entries each as proof, so guessing does not win.

## Cases

| Case | Setting | State |
|---|---|---|
| `case01` Die stehengebliebene Uhr | country house, 1894 | written and played by hand |
| `case02` Der gestrichene Monolog | small theatre, 1926 | written by an agent as a test of the case-writing tools; passes all checks, but not yet polished (known weak points: one coincidence in the plot, a contradiction that is cheap to reach, one long route through the house) |

The start screen offers the other case as a button.

## Check that it works

```bash
bash tests/run_tests.sh
```

It checks every case (fair and solvable, map fits the story, dialog plays through) and plays every case to the end over the server.
For the page itself, open `http://127.0.0.1:8777/?autotest=1`: the detective walks to every object and one person by himself; the browser tab title then reads `AUTOTEST PASS`.

## Folders

| Folder | Content |
|---|---|
| `game/` | server and game logic (keeps the solution away from the browser) |
| `web/` | the page |
| `cases/<id>/` | `case.json` (the whole case), `world_plan.json`, `world/` (built map), `questions.json` (test questions) |
| `tools/` | checkers and the map builder for writing new cases |
| `tests/` | the checks above |

## Write a new case

A case is data, not code: put a new folder under `cases/`.

1. Write `case.json` (format: see `cases/case01/case.json`), then `python3 tools/check_case.py cases/<id>/case.json`.
2. Write `world_plan.json`, then `python3 tools/build_world.py cases/<id>/case.json cases/<id>/world_plan.json cases/<id>/world`.
3. Add the `dialog` block, then `python3 tools/check_dialog.py cases/<id>/case.json`.
4. Measure how well your model understands questions: `python3 tools/classify_test.py cases/<id>/case.json cases/<id>/questions.json --llm http://127.0.0.1:11434/v1 qwen3.5:9b`.

## State of testing (05.12.2026)

- Tested: all checks, the server, and the page in a headless Chromium on Ubuntu, without a language model.
- Tested: matching free questions to topics with a larger hosted model (49 of 52 test questions right for case 1).
- **Not tested yet:** `./install.sh --model`, and the game with `qwen3.5:9b` on an 8 GB card. If the model is slow or misunderstands often, run step 4 above to get numbers.

## Licence

MIT, see `LICENSE`.
