"""The desk's door: one password, this machine only, and no other page may drive it."""

import http.client
import json
import threading
import time
from http.server import ThreadingHTTPServer

import pytest
from conftest import PASSWORD, small

from blockwork_scnd import desk as desk_module
from blockwork_scnd.desk import Desk, handler
from blockwork_scnd.workspace import Workspace


class Page:
    def __init__(self, port):
        self.port, self.cookie = port, ""

    def ask(self, path, body=None, raw=None, **headers):
        line = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        send = {"Cookie": self.cookie, "X-SCND": "1"} | {k.replace("_", "-"): v for k, v in headers.items()}
        line.request("GET" if body is None and raw is None else "POST", path, raw if raw is not None else None if body is None else json.dumps(body), send)
        reply = line.getresponse()
        data = reply.read()
        if reply.getheader("Set-Cookie"):
            self.cookie = reply.getheader("Set-Cookie").split(";")[0]
        self.headers = reply.headers
        return reply.status, json.loads(data) if reply.getheader("Content-Type", "").startswith("application/json") else data

    def wait(self, case):
        for _ in range(600):
            told = self.ask(f"/api/case/{case}")[1]
            if not told["busy"]:
                return told
            time.sleep(0.1)
        raise AssertionError("the desk never finished")


@pytest.fixture
def page(tmp_path):
    server = ThreadingHTTPServer(("127.0.0.1", 0), None)
    server.RequestHandlerClass = handler(Desk(Workspace(tmp_path)), server.server_port)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield Page(server.server_port)
    server.shutdown()
    server.server_close()


def test_nothing_opens_without_the_password(page):
    for path in ("state", "world", "case/kettles", "case/kettles/sheet", "case/kettles/result/x"):
        assert page.ask(f"/api/{path}")[0] == 401
    for path in ("samples", "case/kettles/engines", "world/use", "signout"):
        assert page.ask(f"/api/{path}", {})[0] == 401
    assert page.ask("/api/case/kettles/sheet", raw=b"x")[0] == 401


def test_password_is_set_once(page):
    assert page.ask("/api/door")[1] == {"set": False, "open": False}
    assert page.ask("/api/password", {"password": "short"})[0] == 400
    assert page.ask("/api/password", {"password": PASSWORD})[0] == 200
    assert "HttpOnly" in page.headers["Set-Cookie"] and "SameSite=Strict" in page.headers["Set-Cookie"]
    assert page.ask("/api/state")[0] == 200
    assert Page(page.port).ask("/api/password", {"password": "another good password"})[0] == 409
    page.ask("/api/signout", {})
    assert page.ask("/api/state")[0] == 401


def test_guessing_is_slowed(page):
    page.ask("/api/password", {"password": PASSWORD})
    other = Page(page.port)
    assert [other.ask("/api/signin", {"password": f"guess number {k}"})[0] for k in range(5)] == [403] * 5
    status, told = other.ask("/api/signin", {"password": PASSWORD})
    assert status == 429 and "Wait" in told["error"]


def test_another_page_cannot_drive_it(page):
    page.ask("/api/password", {"password": PASSWORD})
    assert page.ask("/api/state", Host="evil.example")[0] == 403
    assert page.ask("/api/samples", {}, Origin="https://evil.example")[0] == 403
    assert page.ask("/api/samples", {}, X_SCND="0")[0] == 403
    assert page.ask("/api/samples", {}, Origin=f"http://127.0.0.1:{page.port}")[0] == 200


def test_files_stay_inside_their_folders(page):
    assert page.ask("/desk/")[0] == 200 and page.ask("/viewer/panels/answer.js")[0] == 200
    assert "default-src 'none'" in page.headers["Content-Security-Policy"]
    for path in ("/viewer/../src/blockwork_scnd/lock.py", "/viewer/%2e%2e/pyproject.toml", "/library/sample/library.json", "/desk/../../etc/passwd", "/etc/passwd"):
        assert page.ask(path)[0] == 404, path


def test_odd_names_are_refused(page):
    page.ask("/api/password", {"password": PASSWORD})
    for name in ("..", "%2e%2e", "Kettles", "a%2f..%2fb"):
        assert page.ask(f"/api/case/{name}")[0] in (400, 404), name
    page.ask("/api/samples", {})
    assert page.ask("/api/case/kettles/pick", {"engine": "../../x"})[0] == 400
    assert page.ask("/api/case/kettles/plan", {"minutes": 1})[0] == 409
    assert page.ask("/api/case/kettles/sheet", raw=b"0" * (desk_module.LARGEST_REQUEST + 1))[0] == 409


def test_a_whole_study_through_the_desk(page, tmp_path):
    page.ask("/api/password", {"password": PASSWORD})
    assert page.ask("/api/samples", {})[1]["added"] == ["kettles", "lanterns"]
    small(tmp_path)
    assert page.ask("/api/case/kettles/engines", {})[0] == 200
    assert page.ask("/api/case/kettles/engines", {})[0] == 409, "one job at a time"
    told = page.wait("kettles")
    assert len(told["engines"]["engines"]) == 20
    assert page.ask("/api/case/kettles/pick", {"engine": told["engines"]["engines"][3]["id"]})[0] == 200
    status, sheet = page.ask("/api/case/kettles/sheet")
    assert status == 200 and sheet[:2] == b"PK"
    status, told = page.ask("/api/case/kettles/sheet", raw=b"not a sheet")
    assert status == 400 and "Excel" in told["error"]
    assert page.ask("/api/case/kettles/sheet", raw=sheet)[0] == 200
    assert page.ask("/api/case/kettles/plan", {"minutes": 0.05})[0] == 200
    plan = page.ask("/api/case/kettles")[1]["plan"]
    assert plan["tests"] == plan["scenarios"] * plan["networks"]["tested"] and plan["seconds"] <= 3.1
    assert page.ask("/api/case/kettles/start", {})[0] == 200
    told = page.wait("kettles")
    assert told["task"]["error"] is None and told["runs"][0]["ready"] and told["runs"][0]["done"] == plan["scenarios"]
    status, packed = page.ask(f"/api/case/kettles/result/{told['runs'][0]['id']}")
    assert status == 200 and packed[:2] == b"PK"
