import base64
import hashlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from opic.storage import dump_csv  # noqa: E402


class Response:
    def __init__(self, status, data=None):
        self.status_code = status
        self.data = data

    def json(self):
        return self.data


def sha(text):
    return hashlib.sha1(text.encode()).hexdigest()


class FakeGitHub:
    """Just enough of the REST API. `files` maps branch -> {path: text}."""

    def __init__(self, main=None):
        self.files = {"main": dict(main or {})}
        self.before_put = []  # callables run once, just before a PUT is applied
        self.fail = None  # status code or exception for every request
        self.puts = []
        self.large = False

    def request(self, method, url, headers=None, timeout=None, params=None, json=None):
        assert timeout and headers["User-Agent"] == "opic-app"
        if isinstance(self.fail, Exception):
            raise self.fail
        if self.fail:
            return Response(self.fail)
        path = url.split("/repos/me/opic", 1)[1]
        if path == "":
            return Response(200, {"default_branch": "main"})
        if path.startswith("/git/ref/heads/"):
            branch = path.rsplit("/", 1)[1]
            if branch in self.files:
                return Response(200, {"object": {"sha": "head-" + branch}})
            return Response(404)
        if path == "/git/refs":
            self.files[json["ref"].rsplit("/", 1)[1]] = dict(self.files["main"])
            return Response(201)
        if path.startswith("/git/blobs/"):
            text = next(t for files in self.files.values() for t in files.values()
                        if sha(t) == path.rsplit("/", 1)[1])
            return Response(200, {"content": base64.b64encode(text.encode()).decode()})
        name = path.removeprefix("/contents/")
        if method == "GET":
            files = self.files.get(params["ref"], {})
            if name not in files:
                return Response(404)
            text = files[name]
            content = "" if self.large else base64.encodebytes(text.encode()).decode()
            return Response(200, {"content": content, "sha": sha(text), "size": len(text)})
        if self.before_put:
            self.before_put.pop(0)()
        files = self.files[json["branch"]]
        current = sha(files[name]) if name in files else None
        if json.get("sha") != current:
            return Response(409 if json.get("sha") else 422)
        files[name] = base64.b64decode(json["content"]).decode()
        self.puts.append(name)
        return Response(200, {})


class FakeTimer:
    created = []

    def __init__(self, delay, function):
        self.delay, self.function = delay, function
        self.daemon = False
        FakeTimer.created.append(self)

    def start(self):
        pass


def item(item_id, term, meaning, en="", ko=""):
    return {"id": item_id, "term": term, "meaning": meaning, "example_en": en,
            "example_ko": ko, "created_at": "2026-01-01 00:00:00"}


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    folder = tmp_path / "data"
    folder.mkdir()
    words = [item("w1", "messy", "지저분한"), item("w2", "layout", "구조, 배치")]
    idioms = [
        item("i1", "be close to", "~와 가깝다", "The new place is close to my office.",
             "새집은 회사에서 가까워요."),
        item("i2", "be far from", "~와 멀다", "My old house was far from the station.",
             "예전 집은 역에서 멀었어요."),
    ]
    for table, rows in (("words", words), ("idioms", idioms), ("reviews", [])):
        (folder / f"{table}.csv").write_text(dump_csv(rows, table), encoding="utf-8", newline="")
    monkeypatch.setenv("OPIC_DATA_DIR", str(folder))
    return folder
