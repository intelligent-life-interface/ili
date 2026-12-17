"""log-collector: block detection, timestamp handling, rate limit, skip list.
No Docker and no database needed — the container and the sink are fakes."""
from datetime import datetime, timezone

from app.log_collector import runner
from app.log_collector.block_parser import BlockParser
from app.log_collector.follower import Follower, _split_ts, parse_iso
from app.log_collector.rate_limit import RateLimiter

TS = "2026-10-25T12:00:00.5Z"


def test_traceback_becomes_one_block_with_exception_headline():
    p = BlockParser("web")
    lines = [
        "INFO starting",
        "Traceback (most recent call last):",
        '  File "/app/x.py", line 3, in <module>',
        "    boom()",
        "ValueError: kaputt",
        "INFO weiter",
    ]
    blocks = [b for line in lines for b in p.feed(TS, line)]
    assert len(blocks) == 1
    b = blocks[0]
    assert b.level == "ERROR"
    assert b.headline == "ValueError: kaputt"
    assert "INFO starting" in b.context  # pre-context
    assert "INFO weiter" not in b.context
    assert b.ts == TS


def test_open_block_is_flushed_when_forced():
    p = BlockParser("db")
    assert p.feed(TS, "ERROR: relation does not exist") == []
    blocks = p.flush_stale(force=True)
    assert len(blocks) == 1 and blocks[0].service == "db"
    assert p.flush_stale(force=True) == []


def test_ignored_and_normal_lines_produce_nothing():
    p = BlockParser("web")
    for line in ["GET / 200", "DEBUG Error: only debug", "healthcheck failed? no, ping ok"]:
        assert p.feed(TS, line) == []
    assert p.flush_stale(force=True) == []


def test_parse_iso_handles_docker_nanoseconds_and_trimmed_zeros():
    a = parse_iso("2026-10-25T12:00:00.123456789Z")
    b = parse_iso("2026-10-25T12:00:00.5Z")
    c = parse_iso("2026-10-25T12:00:00+00:00")
    assert a == datetime(2026, 10, 25, 12, 0, 0, 123456, tzinfo=timezone.utc)
    assert b.microsecond == 500000
    assert c < a < b
    assert parse_iso("kein datum") is None


def test_split_ts():
    ts, msg = _split_ts("2026-10-25T12:00:00.1Z hello world")
    assert ts == "2026-10-25T12:00:00.1Z" and msg == "hello world"
    ts, msg = _split_ts("no timestamp here")
    assert msg == "no timestamp here" and parse_iso(ts) is not None


def test_rate_limiter_caps_and_counts_suppressed():
    rl = RateLimiter(max_per_window=2)
    assert [rl.allow("x") for _ in range(4)] == [True, True, False, False]
    assert rl.allow("y") is True
    assert rl.take_suppressed() == {"x": 2}
    assert rl.take_suppressed() == {}


class _FakeContainer:
    def __init__(self, name, lines, labels=None):
        self.id = name + "-id"
        self.name = name
        self.labels = labels or {}
        self._lines = lines

    def logs(self, **kwargs):
        # Deliberately not line-aligned chunks
        data = "".join(f"{ts} {msg}\n" for ts, msg in self._lines).encode()
        return [data[i:i + 7] for i in range(0, len(data), 7)]


def test_follower_resumes_after_stored_ts_and_splits_chunks():
    lines = [
        ("2026-10-25T12:00:00.1Z", "ERROR: alt, schon gespeichert"),
        ("2026-10-25T12:00:01.2Z", "ERROR: neu"),
        ("2026-10-25T12:00:02Z", "INFO ok"),
    ]
    got = []
    f = Follower(_FakeContainer("proj", lines), "2026-10-25T12:00:00.100000+00:00", 24,
                 got.append, RateLimiter(10))
    f.run()
    assert [b.headline for b in got] == ["ERROR: neu"]
    assert got[0].ts == "2026-10-25T12:00:01.2Z"
    assert f.last_seen == "2026-10-25T12:00:02Z"


def test_resume_with_second_precision_skips_rest_of_traceback():
    """Podman prints whole seconds — the cursor is the last READ line, so a
    restart must not re-ingest the tail of an already stored traceback."""
    lines = [
        ("2026-10-26T00:03:30+01:00", "ERROR: schon gespeichert"),
        ("2026-10-26T00:03:31+01:00", "Traceback (most recent call last):"),
        ("2026-10-26T00:03:31+01:00", "ValueError: schon gespeichert"),
        ("2026-10-26T00:03:40+01:00", "ERROR: wirklich neu"),
    ]
    got = []
    Follower(_FakeContainer("proj", lines), "2026-10-26T00:03:31+01:00", 24,
             got.append, RateLimiter(10)).run()
    assert [b.headline for b in got] == ["ERROR: wirklich neu"]


def test_save_cursors_only_writes_moved_positions(monkeypatch):
    writes = []
    monkeypatch.setattr(runner.log_db_service, "set_cursor", lambda s, ts: writes.append((s, ts)))
    c = runner.Collector(client=None)
    f = Follower(_FakeContainer("proj", []), None, 24, lambda b: None, RateLimiter(10))
    c.followers["proj-id"] = f
    c.save_cursors()
    f.last_seen = "2026-10-26T00:03:31+01:00"
    c.save_cursors()
    c.save_cursors()
    assert writes == [("proj", "2026-10-26T00:03:31+01:00")]


def test_blocks_go_through_queue_and_full_queue_counts_drops(monkeypatch):
    monkeypatch.setattr(runner, "_QUEUE_MAX", 1)
    c = runner.Collector(client=None)
    p = BlockParser("proj")
    p.feed(TS, "ERROR: eins")
    block = p.flush_stale(force=True)[0]
    c.write_block(block)
    c.write_block(block)
    assert c.queue.qsize() == 1 and c.dropped == 1
    row = c.queue.get_nowait()
    assert row["service"] == "proj" and row["ts"] == TS and row["source"] == "container"


def test_collector_skips_api_and_itself(monkeypatch):
    monkeypatch.setenv("LOG_COLLECTOR_SKIP", "secret-box")
    monkeypatch.setattr(runner.log_db_service, "get_cursor", lambda *a, **k: None)
    started = []
    monkeypatch.setattr(runner.Follower, "start", lambda self: started.append(self.service))
    c = runner.Collector(client=None)
    c.ensure_follower(_FakeContainer("ili-api", [], {"com.docker.compose.service": "api"}))
    c.ensure_follower(_FakeContainer("ili-log-collector", [], {"com.docker.compose.service": "log-collector"}))
    c.ensure_follower(_FakeContainer("secret-box", []))
    c.ensure_follower(_FakeContainer("ili-web", [], {"com.docker.compose.service": "web"}))
    c.ensure_follower(_FakeContainer("my-project", []))
    assert started == ["ili-web", "my-project"]
