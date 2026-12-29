import pytest
import requests

from conftest import FakeGitHub, FakeTimer, item
from opic.storage import GitHubConfig, Storage, dump_csv, merge_rows, parse_csv

CONFIG = GitHubConfig("secret-token", "me/opic")


def seeded(data_dir):
    return {f"data/{t}.csv": (data_dir / f"{t}.csv").read_bytes().decode("utf-8")
            for t in ("words", "idioms", "reviews")}


def connect(data_dir, fake):
    FakeTimer.created = []
    return Storage(data_dir, CONFIG, session=fake, timer_factory=FakeTimer, sleep=lambda s: None)


def remote(fake, table="words"):
    return {r["id"]: r for r in parse_csv(fake.files["data"][f"data/{table}.csv"], table)}


def put_remote(fake, rows, table="words"):
    fake.files["data"][f"data/{table}.csv"] = dump_csv(rows, table)


def ids(storage, table="words"):
    return {r["id"] for r in storage.read(table)}


def test_local_crud(data_dir):
    storage = Storage(data_dir)
    row = storage.add("words", {"term": "a, \"b\"", "meaning": "여러\n줄"})
    assert row["id"].startswith("w") and len(row["id"]) > 8
    assert storage.read("words")[-1] == row
    assert storage.update("words", row["id"], {"meaning": "x"})
    assert storage.read("words")[-1]["meaning"] == "x"
    assert storage.delete("words", row["id"]) and not storage.delete("words", row["id"])
    assert (data_dir / "words.csv").read_bytes().startswith(b"\xef\xbb\xbf")
    assert b"\r\r" not in (data_dir / "words.csv").read_bytes()
    assert not list(data_dir.glob("*.tmp"))
    assert storage.status()[0] == "off"


def test_cp949_file_from_excel_is_readable(data_dir):
    (data_dir / "words.csv").write_bytes("id,term,meaning\r\n,a,뜻\r\n".encode("cp949"))
    rows = Storage(data_dir).read("words")
    assert rows[0]["meaning"] == "뜻" and rows[0]["id"].startswith("w")


@pytest.mark.parametrize("base,local,remote_,expected", [
    ([1], [1], [], []),                    # deleted remotely
    ([1], [], [1], []),                    # deleted locally
    ([], [1], [2], [2, 1]),                # both added
])
def test_merge_add_delete(base, local, remote_, expected):
    make = lambda numbers: [item(str(n), "t", "m") for n in numbers]
    assert [r["id"] for r in merge_rows(make(base), make(local), make(remote_))] == [
        str(n) for n in expected]


def test_merge_conflicts():
    base, mine, theirs = item("1", "a", "a"), item("1", "a", "mine"), item("1", "a", "theirs")
    assert merge_rows([base], [mine], [theirs]) == [mine]
    assert merge_rows([base], [base], [theirs]) == [theirs]
    assert merge_rows([base], [], [theirs]) == [theirs]  # edit beats delete
    assert merge_rows([base], [mine], []) == [mine]


def test_creates_branch_and_uploads_local(data_dir):
    fake = FakeGitHub(main=seeded(data_dir))
    Storage(data_dir).add("words", {"term": "offline", "meaning": "뜻"})
    storage = connect(data_dir, fake)
    storage.start()
    assert storage.status()[0] == "synced"
    assert "offline" in {r["term"] for r in remote(fake).values()}
    assert fake.puts == ["data/words.csv"]


def test_uploads_when_repo_has_no_data_files(data_dir):
    fake = FakeGitHub()
    connect(data_dir, fake).start()
    assert set(remote(fake)) == {"w1", "w2"}


def test_fresh_checkout_takes_remote_including_deletions(data_dir):
    fake = FakeGitHub(main=seeded(data_dir))
    fake.files["data"] = dict(fake.files["main"])
    put_remote(fake, [item("w2", "layout", "바뀜"), item("w9", "new", "새")])
    storage = connect(data_dir, fake)
    storage.start()
    assert ids(storage) == {"w2", "w9"}  # w1 is not resurrected from the seed
    assert storage.read("words")[0]["meaning"] == "바뀜"
    assert fake.puts == []


def test_first_sync_stale_checkout_ends_identical_to_remote(data_dir):
    # main HEAD (= local) moved past the fork: w1 was edited and w3 added there,
    # then the phone edited w1 again and deleted w3 on the data branch.
    fork = seeded(data_dir)
    local = Storage(data_dir)
    local.update("words", "w1", {"meaning": "v1"})
    added = local.add("words", {"term": "later", "meaning": "l"})
    fake = FakeGitHub(main=seeded(data_dir))
    fake.files["data"] = fork
    rows = [item("w1", "messy", "v2"), item("w2", "layout", "구조, 배치")]
    put_remote(fake, rows)
    storage = connect(data_dir, fake)
    storage.start()
    assert storage.read("words") == rows == list(remote(fake).values())
    assert added["id"] not in ids(storage) and fake.puts == []


def test_first_sync_keeps_new_local_row_and_missing_remote_row(data_dir):
    fake = FakeGitHub(main=seeded(data_dir))
    fake.files["data"] = dict(fake.files["main"])
    local = Storage(data_dir)
    local.delete("words", "w1")  # as in an old checkout: present remotely, missing here
    new = local.add("words", {"term": "pc", "meaning": "p"})
    storage = connect(data_dir, fake)
    storage.start()
    expected = {"w1", "w2", new["id"]}
    assert ids(storage) == expected and set(remote(fake)) == expected


def test_existing_branch_merges_local_and_remote(data_dir):
    fake = FakeGitHub(main=seeded(data_dir))
    fake.files["data"] = dict(fake.files["main"])
    put_remote(fake, list(remote(fake).values()) + [item("w8", "cloud", "c")])
    Storage(data_dir).add("words", {"term": "pc", "meaning": "p"})
    storage = connect(data_dir, fake)
    storage.start()
    assert {r["term"] for r in storage.read("words")} >= {"cloud", "pc", "messy"}
    assert {r["term"] for r in remote(fake).values()} >= {"cloud", "pc"}


def test_write_is_debounced_and_pushed(data_dir):
    fake = FakeGitHub(main=seeded(data_dir))
    storage = connect(data_dir, fake)
    storage.start()
    storage.add("words", {"term": "a", "meaning": "b"})
    storage.add("words", {"term": "c", "meaning": "d"})
    assert len(FakeTimer.created) == 1 and FakeTimer.created[0].delay == 3.0
    assert storage.status()[0] == "pending" and fake.puts == []
    FakeTimer.created[0].function()
    assert storage.status()[0] == "synced" and len(remote(fake)) == 4


def test_conflict_refetches_and_merges(data_dir):
    fake = FakeGitHub(main=seeded(data_dir))
    storage = connect(data_dir, fake)
    storage.start()
    fake.before_put.append(lambda: put_remote(
        fake, list(remote(fake).values()) + [item("w7", "phone", "p")]))
    storage.add("words", {"term": "pc", "meaning": "b"})
    storage.delete("words", "w1")
    FakeTimer.created[-1].function()
    assert storage.status()[0] == "synced"
    assert "w1" not in remote(fake) and "w7" in remote(fake) and "w7" in ids(storage)
    assert set(remote(fake)) == ids(storage)


def test_row_added_during_push_is_not_lost(data_dir):
    fake = FakeGitHub(main=seeded(data_dir))
    storage = connect(data_dir, fake)
    storage.start()
    storage.add("words", {"term": "first", "meaning": "1"})
    fake.before_put.append(lambda: storage.add("words", {"term": "during", "meaning": "2"}))
    FakeTimer.created[-1].function()
    assert storage.status()[0] == "pending"
    assert len(FakeTimer.created) == 2
    FakeTimer.created[-1].function()
    assert storage.status()[0] == "synced"
    assert {"first", "during"} <= {r["term"] for r in remote(fake).values()}
    assert {"first", "during"} <= {r["term"] for r in storage.read("words")}


@pytest.mark.parametrize("failure", [401, 500, requests.ConnectionError("secret-token")])
def test_errors_are_visible_without_token_and_retry_works(data_dir, failure):
    fake = FakeGitHub(main=seeded(data_dir))
    storage = connect(data_dir, fake)
    storage.start()
    fake.fail = failure
    storage.add("words", {"term": "kept", "meaning": "k"})
    FakeTimer.created[-1].function()
    state, message = storage.status()
    assert state == "error" and message and "secret-token" not in message
    assert "kept" in {r["term"] for r in storage.read("words")}
    fake.fail = None
    storage.retry()
    assert storage.status()[0] == "synced"
    assert "kept" in {r["term"] for r in remote(fake).values()}
    assert "secret-token" not in repr(CONFIG)


def test_offline_start_keeps_local(data_dir):
    fake = FakeGitHub()
    fake.fail = requests.Timeout()
    storage = connect(data_dir, fake)
    storage.start()
    assert storage.status()[0] == "error" and ids(storage) == {"w1", "w2"}


def test_large_file_uses_blob(data_dir):
    fake = FakeGitHub(main=seeded(data_dir))
    fake.files["data"] = dict(fake.files["main"])
    put_remote(fake, [item("w9", "big", "b")])
    fake.large = True
    storage = connect(data_dir, fake)
    storage.start()
    assert ids(storage) == {"w9"}


def test_refresh_pulls_other_devices_changes(data_dir):
    fake = FakeGitHub(main=seeded(data_dir))
    storage = connect(data_dir, fake)
    storage.start()
    storage.refresh()
    assert not FakeTimer.created  # synced moments ago
    put_remote(fake, list(remote(fake).values()) + [item("w6", "later", "l")])
    storage.refresh(max_age=-1)
    FakeTimer.created[-1].function()
    assert "w6" in ids(storage)
