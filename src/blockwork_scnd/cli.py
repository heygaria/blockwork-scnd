"""The commands. A person mostly uses `scnd desk`; the rest is there for Claude Code and for checks."""

import argparse
import getpass
import json
import sys
from pathlib import Path

from blockwork_scnd import __version__
from blockwork_scnd.contract import ContractError


def here(args):
    from blockwork_scnd.workspace import Workspace

    return Workspace(Path(args.folder))


def show(body) -> None:
    print(json.dumps(body, indent=1, ensure_ascii=False))


def one_engine(space, case_id: str) -> str:
    engine = space.picked(case_id)
    if not engine:
        raise ContractError("No engine is picked for this case yet. Pick one on the desk.")
    return engine


def do_desk(args) -> None:
    from blockwork_scnd.desk import serve

    serve(here(args), port=args.port, show=not args.quiet)


def do_check(args) -> int:
    from blockwork_scnd.checks import check_library

    result = check_library(here(args).library(), args.trials)
    print(f"{result['functions']} functions. {result['twins']} twins agree with Python on {result['trials']} random cases each; largest gap {result['largest_gap']:.1e}.")
    for name, why in result["skipped"].items():
        print(f"Skipped {name}: {why}")
    for problem in result["problems"]:
        print(f"Problem: {problem}")
    return 1 if result["problems"] or result["skipped"] else 0


def do_brief(args) -> int:
    """Check a brief, and file it as a case when it is sound."""
    from blockwork_scnd.model import check_case
    from blockwork_scnd.workspace import SLUG

    space, case = here(args), json.loads(Path(args.file).read_text(encoding="utf-8"))
    problems = check_case(case) + ([] if SLUG.match(args.case) else ["A case name uses small letters, digits and dashes."])
    for problem in problems:
        print(problem)
    if problems:
        return 1
    space._save(args.case, "case.json", case)
    print(f"Filed as {args.case}. Open the desk to build its engines.")
    return 0


def do_engines(args) -> None:
    built = here(args).build_engines(args.case, args.count)
    print(f"{len(built['engines'])} engines out of {built['possible']} that fit together.")
    for row in built["engines"]:
        if "problem" in row:
            print(f"{row['rank']:2d}  {row['id']}  {row['problem']}")
        else:
            print(f"{row['rank']:2d}  {row['id']}  {row['price'] / 1e7:8.2f} Cr  {'inside every limit' if row['meets_limits'] else 'misses a limit':18s}  {'; '.join(row['answer']['names'])}")


def do_numbers(args) -> None:
    """The rows on the picked engine's sheet that rest on weak sources, for research."""
    space = here(args)
    engine = one_engine(space, args.case)
    if space._load(args.case, f"engines/{engine}/first.json") is None:
        space.make_sheet(args.case, engine)
    show(space.to_research(args.case, engine, args.grade))


def do_fill(args) -> None:
    space = here(args)
    count = space.fill_sheet(args.case, one_engine(space, args.case), json.loads(Path(args.file).read_text(encoding="utf-8")))
    print(f"{count} estimates are on the sheet, each with its source.")


def do_rates(args) -> None:
    count = here(args).add_rates(json.loads(Path(args.file).read_text(encoding="utf-8")))
    print(f"{count} market rates are filed. The next sheet you download shows them beside its own estimates, and marks the ones more than 15% apart.")


def do_world(args) -> None:
    from blockwork_scnd import world

    space = here(args)
    store = space.world()
    if args.portwatch:
        found = world.fetch_portwatch()
        have = {e["id"] for e in store.events()}
        for event in found:
            if event["id"] not in have:
                store.add_event(event, "feed")
                print(f"  {event['name']}: {event['story']}")
        print(f"{len(found)} PortWatch events read, {sum(e['id'] not in have for e in found)} new. {world.PORTWATCH_CREDIT}")
    if args.add:
        for event in json.loads(Path(args.add).read_text(encoding="utf-8")):
            store.add_event(event, "seed")
            print(f"Added {event['id']}.")
    size = store.size()
    print(f"World Model: {size['facts']} facts, {size['human']} of them corrected by a person, and {size['events']} disruptions.")


def do_open(args) -> None:
    """Unlock a result file into a new folder, then rerun part of it to prove the engine inside still gives the same answers."""
    from blockwork_scnd.pack import open_full
    from blockwork_scnd.workspace import replay

    names = open_full(Path(args.file), getpass.getpass("Password: "), Path(args.into))
    print(f"{len(names)} files unlocked into {args.into}, and each matches its fingerprint.")
    again = replay(Path(args.into))
    print(f"{again['same']} of {again['checked']} scenarios give the same answer when run again.")


def do_skills(args) -> None:
    """Put this version's Claude Code commands and guides into the working folder, so a private library has them too."""
    import shutil

    from blockwork_scnd.workspace import frame_folder

    root = Path(args.folder).resolve()
    for name, target in (("skills", root / ".claude" / "skills"), ("docs", root / "docs")):
        for path in sorted(p for p in frame_folder(name).rglob("*") if p.is_file()):
            place = target / path.relative_to(frame_folder(name))
            place.parent.mkdir(parents=True, exist_ok=True)
            if place.resolve() != path.resolve():
                shutil.copyfile(path, place)
    print(f"The commands are in {root / '.claude' / 'skills'}: /scnd-brief, /scnd-research and /scnd-function.")


def do_gpu(args) -> None:
    from blockwork_scnd.gpu import measure
    from blockwork_scnd.job import Job

    space = here(args)
    engine = one_engine(space, args.case)
    first = space._load(args.case, f"engines/{engine}/first.json")
    if first is None:
        raise ContractError("Make the sheet first.")
    show(measure(Job(space.engine_folder(args.case, engine), space.case(args.case), first["rows"], first["events"])))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="scnd", description="Design a supply chain network from a library of small functions.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--folder", default=".", help="the working folder (default: here)")
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name, run, help_text, *options):
        command = commands.add_parser(name, help=help_text)
        for names, settings in options:
            command.add_argument(*names, **settings)
        command.set_defaults(run=run)

    case = (["case"], {"help": "the case's short name"})
    add("desk", do_desk, "open the desk in your browser", (["--port"], {"type": int, "default": 8427}), (["--quiet"], {"action": "store_true", "help": "do not open the browser"}))
    add("brief", do_brief, "check a brief and file it as a case", case, (["file"], {"help": "the brief, a .json file"}))
    add("engines", do_engines, "build the engines for a case", case, (["--count"], {"type": int, "default": 20}))
    add("numbers", do_numbers, "list the sheet's numbers that need research", case, (["--grade"], {"default": "D", "choices": list("ABCD"), "help": "this grade and weaker (default D)"}))
    add("fill", do_fill, "put researched numbers on the sheet", case, (["file"], {"help": "a .json list of variable, item, low, expected, high, source, grade"}))
    add("rates", do_rates, "file market rates as a second source for later sheets", (["file"], {"help": "a .json list of variable, item, unit, low, expected, high, source, grade"}))
    add("world", do_world, "look at the World Model, or add to it", (["--portwatch"], {"action": "store_true", "help": "read recent port disruptions from the IMF"}), (["--add"], {"help": "a .json list of disruptions"}))
    add("check", do_check, "check every function and twin in the library", (["--trials"], {"type": int, "default": 200}))
    add("open", do_open, "unlock a result file and prove it still runs", (["file"], {}), (["into"], {"help": "a new folder"}))
    add("skills", do_skills, "put the Claude Code commands into this folder")
    add("gpu", do_gpu, "measure whether this Mac's graphics chip would help", case)
    args = parser.parse_args(argv)
    try:
        return args.run(args) or 0
    except (ContractError, OSError, json.JSONDecodeError) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
