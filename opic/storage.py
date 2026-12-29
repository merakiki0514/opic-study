"""CSV storage with optional GitHub sync. Does not import streamlit."""
import base64
import csv
import hashlib
import io
import os
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import requests

from .memory import TS_FORMAT, now_kst

ITEM_COLUMNS = ["id", "term", "meaning", "example_en", "example_ko", "created_at"]
REVIEW_COLUMNS = ["id", "ts", "item_id", "mode", "correct"]
TABLES = {"words": ITEM_COLUMNS, "idioms": ITEM_COLUMNS, "reviews": REVIEW_COLUMNS}
ID_PREFIX = {"words": "w", "idioms": "i", "reviews": "r"}
DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"


@dataclass(frozen=True)
class GitHubConfig:
    token: str = field(repr=False)
    repo: str
    branch: str = "data"


class GitHubError(Exception):
    pass


def default_data_dir():
    return Path(os.environ.get("OPIC_DATA_DIR") or DEFAULT_DATA_DIR)


def parse_csv(text, table):
    columns = TABLES[table]
    rows = []
    for raw in csv.DictReader(io.StringIO(text.lstrip("\ufeff"), newline="")):
        row = {c: (raw.get(c) or "") for c in columns}
        if not any(row.values()):
            continue
        if not row["id"]:  # typed by hand in Excel: derive a stable id
            digest = hashlib.sha1("|".join(row.values()).encode()).hexdigest()
            row["id"] = ID_PREFIX[table] + digest[:12]
        rows.append(row)
    return rows


def dump_csv(rows, table):
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, TABLES[table], extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return "\ufeff" + out.getvalue()


def merge_rows(base, local, remote):
    """3-way merge by id. Both sides changed: a modification beats a deletion, else local."""
    b, l, r = ({row["id"]: row for row in rows} for rows in (base, local, remote))
    merged = []
    for key in list(r) + [k for k in l if k not in r]:
        old, mine, theirs = b.get(key), l.get(key), r.get(key)
        if mine == old:
            row = theirs
        elif theirs == old:
            row = mine
        else:
            row = mine or theirs
        if row is not None:
            merged.append(row)
    return merged


def _write_atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        for attempt in range(5):
            try:
                os.replace(temp, path)
                return
            except PermissionError:  # Windows: antivirus or Excel holds the file
                if attempt == 4:
                    raise
                time.sleep(0.1)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def _read_text(path):
    data = path.read_bytes()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:  # Excel on Korean Windows may save as CP949
        return data.decode("cp949")


class GitHubClient:
    API = "https://api.github.com"

    def __init__(self, config, session=None):
        self.config = config
        self.session = session or requests.Session()

    def request(self, method, path, ok=(200, 201), accept=(), **kwargs):
        headers = {
            "Authorization": f"Bearer {self.config.token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "opic-app",
        }
        try:
            response = self.session.request(
                method, f"{self.API}/repos/{self.config.repo}{path}",
                headers=headers, timeout=10, **kwargs)
        except requests.RequestException as error:
            raise GitHubError(f"GitHub에 연결하지 못했어요 ({type(error).__name__}).") from None
        if response.status_code in ok or response.status_code in accept:
            return response
        reason = {
            401: "토큰이 올바르지 않거나 만료되었어요",
            403: "권한이 없거나 호출 한도를 넘었어요 (Contents 읽기/쓰기 권한 확인)",
            404: "저장소나 브랜치를 찾을 수 없어요",
        }.get(response.status_code, "GitHub 요청이 실패했어요")
        raise GitHubError(f"{reason} (HTTP {response.status_code}).")

    def get_file(self, path, ref):
        """(text, sha), or (None, None) when the file does not exist."""
        response = self.request("GET", f"/contents/{path}", accept=(404,), params={"ref": ref})
        if response.status_code == 404:
            return None, None
        info = response.json()
        content = info.get("content")
        if not content and info.get("size"):  # over 1 MB: contents API returns nothing
            content = self.request("GET", f"/git/blobs/{info['sha']}").json()["content"]
        return base64.b64decode(content or "").decode("utf-8-sig"), info["sha"]

    def put_file(self, path, text, sha):
        """False when someone else changed the file first."""
        body = {
            "message": f"data: update {path}",
            "content": base64.b64encode(text.encode("utf-8")).decode("ascii"),
            "branch": self.config.branch,
        }
        if sha:
            body["sha"] = sha
        response = self.request("PUT", f"/contents/{path}", accept=(409, 422), json=body)
        return response.status_code in (200, 201)


class Storage:
    def __init__(self, data_dir=None, github=None, session=None, debounce=3.0,
                 timer_factory=threading.Timer, sleep=time.sleep):
        self.data_dir = Path(data_dir) if data_dir else default_data_dir()
        self.github = GitHubClient(github, session) if github else None
        self.debounce = debounce
        self.timer_factory = timer_factory
        self.sleep = sleep
        self._lock = threading.RLock()  # local files and flags
        self._sync_lock = threading.Lock()  # one network sync at a time
        self._dirty = set()
        self._timer = None
        self._busy = False
        self._error = ""
        self._last_sync = None
        self._default_branch = None
        self._branch_ready = False

    # ----- local tables -----

    def _path(self, table):
        return self.data_dir / f"{table}.csv"

    def read(self, table):
        with self._lock:
            path = self._path(table)
            return parse_csv(_read_text(path), table) if path.exists() else []

    def _write(self, table, rows):
        _write_atomic(self._path(table), dump_csv(rows, table))

    def add(self, table, values):
        row = {c: str(values.get(c, "")) for c in TABLES[table]}
        row["id"] = ID_PREFIX[table] + uuid.uuid4().hex[:12]
        stamp = "ts" if table == "reviews" else "created_at"
        row[stamp] = row[stamp] or now_kst().strftime(TS_FORMAT)
        with self._lock:
            self._write(table, self.read(table) + [row])
        self._mark(table)
        return row

    def update(self, table, row_id, changes):
        with self._lock:
            rows = self.read(table)
            row = next((r for r in rows if r["id"] == row_id), None)
            if row is None:
                return False
            row.update({k: str(v) for k, v in changes.items() if k != "id"})
            self._write(table, rows)
        self._mark(table)
        return True

    def delete(self, table, row_id):
        with self._lock:
            rows = self.read(table)
            kept = [r for r in rows if r["id"] != row_id]
            if len(kept) == len(rows):
                return False
            self._write(table, kept)
        self._mark(table)
        return True

    # ----- sync -----

    def _mark(self, table):
        if not self.github:
            return
        with self._lock:
            self._dirty.add(table)
            if self._timer is None:
                self._start_timer(self.debounce, self._push_dirty)

    def _start_timer(self, delay, function):
        self._timer = self.timer_factory(delay, function)
        self._timer.daemon = True
        self._timer.start()

    def _push_dirty(self):
        with self._lock:
            self._timer = None
            tables = [t for t in TABLES if t in self._dirty]
        if tables:
            self._sync(tables)

    def start(self):
        """Pull (and merge) all tables. Network problems only set the status."""
        if self.github:
            self._sync(list(TABLES))

    retry = start

    def refresh(self, max_age=60):
        """Background pull, so changes made on another device show up."""
        if not self.github:
            return
        with self._lock:
            stale = self._last_sync is None or time.monotonic() - self._last_sync > max_age
            if stale and self._timer is None and not self._busy:
                self._dirty.update(TABLES)
                self._start_timer(0, self._push_dirty)

    def status(self):
        with self._lock:
            if not self.github:
                return "off", "이 컴퓨터에만 저장해요."
            if self._error:
                return "error", self._error
            if self._dirty or self._busy:
                return "pending", "GitHub에 저장하는 중이에요."
            return "synced", "GitHub와 동기화됐어요."

    def _sync(self, tables):
        with self._sync_lock:
            with self._lock:
                self._busy = True
                self._last_sync = time.monotonic()
            pending = list(tables)
            try:
                self._ensure_branch()
                while pending:
                    with self._lock:  # writes from now on mark the table again
                        self._dirty.discard(pending[0])
                    self._sync_table(pending[0])
                    pending.pop(0)
                with self._lock:
                    self._error = ""
            except Exception as error:  # shown in the UI; must not kill the thread or app
                message = str(error) if isinstance(error, GitHubError) else (
                    f"동기화 중 오류가 났어요 ({type(error).__name__}).")
                with self._lock:
                    self._dirty.update(pending)
                    self._error = message.replace(self.github.config.token, "***")
                    self._branch_ready = False
            finally:
                with self._lock:
                    self._busy = False

    def _ensure_branch(self):
        if self._branch_ready:
            return
        branch = self.github.config.branch
        self._default_branch = self.github.request("GET", "").json()["default_branch"]
        found = self.github.request("GET", f"/git/ref/heads/{branch}", accept=(404,))
        if found.status_code == 404:
            head = self.github.request("GET", f"/git/ref/heads/{self._default_branch}").json()
            self.github.request(  # 422: another device created it meanwhile
                "POST", "/git/refs", accept=(422,),
                json={"ref": f"refs/heads/{branch}", "sha": head["object"]["sha"]})
        self._branch_ready = True

    def _base_path(self, table):
        config = self.github.config
        folder = f"{config.repo}_{config.branch}".replace("/", "_")
        return self.data_dir / ".sync" / folder / f"{table}.csv"

    def _saved_base(self, table):
        """Rows as last synced, or None before the first sync."""
        path = self._base_path(table)
        return parse_csv(_read_text(path), table) if path.exists() else None

    def _default_rows(self, table):
        text, _ = self.github.get_file(f"data/{table}.csv", self._default_branch)
        return parse_csv(text or "", table)

    def _sync_table(self, table):
        remote_path = f"data/{table}.csv"
        for attempt in range(5):
            if attempt:
                self.sleep(0.5 * attempt)
            text, sha = self.github.get_file(remote_path, self.github.config.branch)
            remote = None if text is None else parse_csv(text, table)
            base, committed = [], []
            if remote is not None:
                base = self._saved_base(table)
                if base is None:
                    committed = self._default_rows(table)
            with self._lock:
                local = self.read(table)
                if remote is None:
                    merged = local
                else:
                    if base is None:
                        # First sync: unchanged committed rows yield to the data branch.
                        # Only ids present here, so an old checkout never deletes rows.
                        ids = {row["id"] for row in local}
                        base = [row for row in committed if row["id"] in ids]
                    elif not self._path(table).exists():
                        local = base
                    merged = merge_rows(base, local, remote)
                    if merged != local or not self._path(table).exists():
                        self._write(table, merged)
                    # local is now "remote plus our own changes"
                    _write_atomic(self._base_path(table), dump_csv(remote, table))
            if merged == remote:
                return
            if self.github.put_file(remote_path, dump_csv(merged, table), sha):
                _write_atomic(self._base_path(table), dump_csv(merged, table))
                return
        raise GitHubError("다른 곳에서 계속 바뀌고 있어 저장하지 못했어요. 다시 시도해 주세요.")
