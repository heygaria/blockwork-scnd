"""The sheet: a person's figures win, ignored rows go neutral, and mistakes come back with their row number."""

import json

import pytest
from conftest import prepare
from openpyxl import load_workbook

from blockwork_scnd.contract import ContractError
from blockwork_scnd.job import Job


def edit(path, sheet, where, column, value):
    book = load_workbook(path)
    page = book[sheet]
    head = [c.value for c in page[1]]
    for row in page.iter_rows(min_row=2):
        if where(dict(zip(head, [c.value for c in row], strict=True))):
            row[head.index(column)].value = value
            break
    else:
        raise AssertionError("no such row")
    book.save(path)


def rate(line):
    return line["key"].startswith("rate_out|")


def test_a_real_figure_replaces_the_estimate_and_is_remembered(study):
    space, engine, path = study
    edit(path, "Numbers", rate, "Your number", 77.5)
    done = space.read_sheet("kettles", engine, path)
    assert done["summary"]["yours"] == 1 and done["learned"] == 1
    row = next(r for r in done["rows"] if r["variable"] == "rate_out" and r["yours"] is not None)
    job = Job(space.engine_folder("kettles", engine), space.case("kettles"), done["rows"], done["events"])
    spot = job.model.items(job.model.specs["rate_out"]).index(row["item"])
    assert (job.model.bands["rate_out"][:, spot] == 77.5).all()
    fact = space.world().fact("rate_out", row["item"])
    assert fact["expected"] == 77.5 and fact["origin"] == "human"
    fresh = space.make_sheet("kettles", engine)
    assert [r for r in space._load("kettles", f"engines/{engine}/first.json")["rows"] if r["variable"] == "rate_out" and r["item"] == row["item"]][0]["expected"] == 77.5
    assert fresh.exists() and space.read_sheet("kettles", engine, path)["learned"] == 0, "the same figure is learned once"


def test_ignored_row_takes_its_neutral_value(study):
    space, engine, path = study
    edit(path, "Numbers", rate, "Use", "Ignore")
    done = space.read_sheet("kettles", engine, path)
    job = Job(space.engine_folder("kettles", engine), space.case("kettles"), done["rows"], done["events"])
    item = next(r["item"] for r in done["rows"] if r["variable"] == "rate_out" and r["use"] == "Ignore")
    spot = job.model.items(job.model.specs["rate_out"]).index(item)
    assert (job.model.bands["rate_out"][:, spot] == job.model.specs["rate_out"]["ignore"]).all()


def test_every_variable_says_what_ignoring_means(study):
    space, _, _ = study
    for name, row in space.library().variables.items():
        assert row["ignore_means"].strip(), name


@pytest.mark.parametrize(("sheet", "where", "column", "value", "words"), [
    ("Numbers", rate, "Your number", "about ten", "holds text where a number belongs"),
    ("Numbers", rate, "Your number", -4, "below zero"),
    ("Numbers", rate, "Low", 10**9, "rise in that order"),
    ("Numbers", rate, "Use", "Maybe", "Use must say Use or Ignore"),
    ("Numbers", rate, "Source", "", "needs a source"),
    ("Numbers", rate, "key", "made_up|x", "added by hand"),
    ("Disruptions", lambda r: True, "Chance: off", 0.99, "must add to 1"),
    ("Disruptions", lambda r: True, "Setting", "Awful", "from their lists"),
])
def test_mistakes_come_back_with_their_row(study, sheet, where, column, value, words):
    space, engine, path = study
    edit(path, sheet, where, column, value)
    with pytest.raises(ContractError, match=words) as told:
        space.read_sheet("kettles", engine, path)
    assert "row " in str(told.value)


def test_unlikely_figure_gets_a_second_look(study):
    space, engine, path = study
    edit(path, "Numbers", rate, "Your number", 5_000_000)
    assert any("Check the unit" in n for n in space.read_sheet("kettles", engine, path)["notes"])


def test_every_hub_or_truck_ignored_is_refused(study):
    space, engine, path = study
    book = load_workbook(path)
    for row in book["Hubs and trucks"].iter_rows(min_row=2):
        row[5].value = "Ignore"
    book.save(path)
    with pytest.raises(ContractError, match="is ignored"):
        space.read_sheet("kettles", engine, path)


def test_a_file_that_is_no_workbook(study, tmp_path):
    space, engine, _ = study
    (tmp_path / "x.xlsx").write_bytes(b"hello")
    with pytest.raises(ContractError, match="does not open as an Excel workbook"):
        space.read_sheet("kettles", engine, tmp_path / "x.xlsx")


def test_research_needs_a_source_and_a_grade(tmp_path):
    space, engine, _ = prepare(tmp_path)
    row = space.to_research("kettles", engine)[0]
    good = {"variable": row["variable"], "item": row["item"], "low": 1, "expected": 2, "high": 3, "source": "https://example.org", "grade": "B"}
    assert space.fill_sheet("kettles", engine, [good]) == 1
    held = json.loads((space.folder("kettles") / f"engines/{engine}/first.json").read_text())["rows"]
    assert next(r for r in held if (r["variable"], r["item"]) == (row["variable"], row["item"]))["source"] == "https://example.org"
    for bad in ({"source": " "}, {"grade": "Z"}, {"low": 9}, {"variable": "nope"}):
        with pytest.raises(ContractError):
            space.fill_sheet("kettles", engine, [good | bad])
