import json
from pathlib import Path

import pytest

from blockwork_scnd import execute
from blockwork_scnd.workspace import Workspace

PASSWORD = "monsoon kettle ferry tariff"


def small(root: Path) -> None:
    """The sample study, cut down so a full run takes a second."""
    path = root / "cases" / "kettles" / "case.json"
    case = json.loads(path.read_text())
    case["counts"]["max"] = 2
    case["nodes"] = case["nodes"][:9] + [n for n in case["nodes"] if n["kind"] != "customer"]
    path.write_text(json.dumps(case))


def prepare(root: Path, count: int = 3):
    space = Workspace(root)
    space.add_sample()
    small(root)
    engine = space.build_engines("kettles", count)["engines"][0]["id"]
    space.pick("kettles", engine)
    return space, engine, space.make_sheet("kettles", engine)


@pytest.fixture
def study(tmp_path):
    return prepare(tmp_path)


@pytest.fixture(scope="session")
def finished(tmp_path_factory):
    """One whole study, from brief to locked file, shared by every check that only reads it."""
    root = tmp_path_factory.mktemp("finished")
    space, engine, sheet = prepare(root)
    space.read_sheet("kettles", engine, sheet)
    space.plan("kettles", engine, minutes=0.05, workers=2)
    run = space.start("kettles", engine)
    assert execute.run(run, 2)
    return {"space": space, "engine": engine, "run": run, "zip": space.finish("kettles", run, PASSWORD)}
