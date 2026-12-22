# blockwork-scnd

Design a supply chain network from a library of small functions. How many warehouses, where, how big, at what yearly price, and what would change the answer.

It is a frame with sockets. Functions plug in at one end, panels plug in at the other, and everything between runs on your own machine.

## Try it

You need [uv](https://docs.astral.sh/uv/getting-started/installation/). Then, in a terminal:

```bash
git clone https://github.com/heygaria/blockwork-scnd
cd blockwork-scnd
uv run scnd desk
```

Your browser opens the desk. Set a password, press **Try the sample study**, and follow the four steps. The kettle maker is the simplest sample. The lantern maker shows a network that already runs, a calendar and a rule with a test. Every number in both is invented.

## How a study runs

| Step | What happens | Block |
| --- | --- | --- |
| Brief | You describe the client, the goal and the hard limits in Claude Code with `/scnd-brief` | `model.py` |
| Engines | Rules remove functions that cannot fit. The rest combine into 20 engines, each tried on this study | `assemble.py`, `chooser.py` |
| Pick | You compare all 20 and pick one. Its functions are copied out and fingerprinted, so nothing changes under it | `workspace.py` |
| Numbers | You download an Excel sheet of every number it needs. Type real figures, ignore rows, choose hubs and trucks | `sheet.py` |
| Count | The desk times your machine and shows the exact number of scenarios, network tests and minutes | `job.py` |
| Run | One button. It uses every core but one, saves as it goes, and carries on after a stop | `execute.py` |
| Result | One locked ZIP: the answer, the engine, its C and JavaScript twins, the sheet and every scenario | `pack.py`, `lock.py` |
| View | The viewer unlocks the ZIP on its own page: the answer, switches whose every setting was run beforehand, before and after, the calendar, the margin and the map | `viewer/` |

Disruptions such as floods, strikes and port queues live in the World Model (`world.py`), each with a likelihood and three levels: good, mid, worst.

## What plugs in

**A function** is a folder: `card.json`, `python.py` and a twin in C or JavaScript. The card says what it needs, what it gives, when it applies, and what happens when it is left out. The frame joins functions by the names on their cards. [How to write one](docs/functions.md).

**A second source** for a number goes in with `uv run scnd rates <file>`. The sheet then shows both, and puts the ones more than 15% apart at the top for a person to settle.

**A number** is a row in `variables.json`: its unit, its range, its source, and the value that means "ignore this".

**A panel** is a row in `viewer/panels.json` and a file in `viewer/panels/`. The row names the parts of the result it draws. A result that lacks one is refused before it is locked. [The blocks that ship](docs/blocks.md).

Your own functions stay in your own private repo. List that folder in `scnd.json` and the desk uses it in place of the sample:

```json
{ "libraries": ["library/mine"] }
```

## How the answers are checked

- **Worked examples.** Every card carries one, and the Python must reproduce it.
- **Twins.** A second version in C or JavaScript, written from the spec by someone who has not seen the Python, must give the same answer on random inputs. `uv run scnd check` runs them all.
- **Replay.** `uv run scnd open <file> <new folder>` unlocks a result, checks every file against its fingerprint, and reruns 2,000 scenarios with the engine inside.

A twin catches slips in code. It passes a wrong formula that both versions followed, so check a new library against a case whose answer you know.

## The decision model

With no key, the rules on each card score the engines. To let Gemini's decision model score them, add a line to a file named `.env` in the working folder:

```
GEMINI_API_KEY=your-key
```

It sees each function's description and general facts such as the goal and the industry. It receives no client name, place or rate. Answers are saved, so the same question gives the same engines next time.

## Limits worth knowing

- Everything runs on the processor. Apple's graphics chip works in 32-bit numbers, which can round a pallet count the other way and flip a limit. `uv run scnd gpu <study>` measures both on your Mac.
- Above 20,000 possible networks, a solver (HiGHS) picks the strongest ones to run.
- The page has a switch for up to eight inputs. The rest stay at their expected level there, and still move in the full run.
- In the sample library, the nearest warehouse by road serves each place.
- Client view hides margins on a shared screen. The file still holds them, so send it only to people who may see everything.
- The lock is as strong as its password. Studies on your own disk are plain files, so keep FileVault on.
- PortWatch disruptions arrive with rough effects guessed from their alert level. Check them before switching one on.

## Licence

MIT. Outlines of countries and states come from Natural Earth (public domain, India point of view).
