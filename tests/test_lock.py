"""The locked file: the right password opens it, anything else is refused, in Python and in the viewer alike."""

import json
import shutil
import subprocess
import zipfile

import pytest
from conftest import PASSWORD

from blockwork_scnd import pack
from blockwork_scnd.contract import ContractError
from blockwork_scnd.lock import Gate, lock, unlock
from blockwork_scnd.workspace import frame_folder


@pytest.fixture
def locked(tmp_path):
    (tmp_path / "plain").write_bytes(bytes(range(256)) * 80_000)  # 20 MB, so it takes three pieces
    lock(tmp_path / "plain", tmp_path / "locked", PASSWORD)
    return tmp_path


def test_round_trip(locked):
    unlock(locked / "locked", locked / "back", PASSWORD)
    assert (locked / "back").read_bytes() == (locked / "plain").read_bytes()
    assert (locked / "plain").read_bytes()[:64] not in (locked / "locked").read_bytes()


def test_wrong_password_and_every_kind_of_change(locked):
    with pytest.raises(ContractError, match="Wrong password"):
        unlock(locked / "locked", locked / "back", PASSWORD + "x")
    whole = (locked / "locked").read_bytes()
    first = 30 + 17 + 8 * 1024 * 1024 + 16
    changes = {
        "one bit": whole[:200] + bytes([whole[200] ^ 1]) + whole[201:], "cut at a piece": whole[:first], "cut short": whole[:-9],
        "extra data": whole + b"more", "pieces swapped": whole[:30] + whole[first:2 * first - 30] + whole[30:first] + whole[2 * first - 30:],
    }
    for name, body in changes.items():
        (locked / "bad").write_bytes(body)
        with pytest.raises(ContractError):
            unlock(locked / "bad", locked / "back", PASSWORD)
            pytest.fail(name)


def test_outside_of_the_file_tells_nothing(finished):
    with zipfile.ZipFile(finished["zip"]) as box:
        assert sorted(box.namelist()) == ["README.txt", "full.lock", "view.lock"]
        body = b"".join(box.read(n) for n in box.namelist())
    for word in (b"Kettles", b"bhiwandi", b"Bhiwandi", b"python.py", b"DEMO-", PASSWORD.encode()):
        assert word not in body


def test_password_is_written_nowhere(finished):
    for path in finished["space"].root.rglob("*"):
        if path.is_file():
            assert PASSWORD.encode() not in path.read_bytes(), path


def test_gate(tmp_path):
    gate = Gate(tmp_path / "gate.json")
    assert not gate.opens("")
    for weak in ("short", "aaaaaaaaaaaaaaaa"):
        with pytest.raises(ContractError):
            gate.set(weak)
    gate.set(PASSWORD)
    assert gate.opens(PASSWORD) and not gate.opens(PASSWORD + " ")
    assert (tmp_path / "gate.json").stat().st_mode & 0o077 == 0


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is missing")
def test_viewer_opens_the_same_file(finished):
    """The viewer's own unlock code, run in Node, against a file the Python side locked."""
    script = """
import { readFileSync } from 'node:fs';
const [, viewer, path, password] = process.argv;
const { openResult } = await import(viewer);
const body = readFileSync(path);
const open = (bytes, word) => openResult(new Blob([bytes]), word).then((r) => r, (e) => ({ refused: e.message }));
const good = await open(body, password);
const bent = Buffer.from(body); bent[Math.floor(400)] ^= 1;
console.log(JSON.stringify({ good, wrong: await open(body, 'not it at all'), bent: await open(bent, password), junk: await open(Buffer.from('hello'), password) }));
"""
    done = subprocess.run(["node", "--input-type=module", "-e", script, (frame_folder("viewer") / "unlock.js").as_uri(), str(finished["zip"]), PASSWORD], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    told = json.loads(done.stdout)
    assert told["good"] == pack.open_view(finished["zip"], PASSWORD)
    assert "Wrong password" in told["wrong"]["refused"] and "refused" in told["bent"] and "no SCND result file" in told["junk"]["refused"]


def test_every_panel_has_its_brick(finished):
    viewer = frame_folder("viewer")
    panels = json.loads((viewer / "panels.json").read_text())
    assert len({p["id"] for p in panels}) == len(panels) and all(p.get("spot", "more") in ("top", "bar", "cards", "side", "tab", "more") for p in panels)
    for panel in panels:
        assert (viewer / "panels" / f"{panel['id']}.js").exists(), panel["id"]
    result = pack.open_view(finished["zip"], PASSWORD)
    assert pack.panels_fit(result, panels) == []
    del result["endings"]
    assert "needs endings" in pack.panels_fit(result, panels)[0]
