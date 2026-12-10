"""Logs the platform can read: one JSON object per line, the time in the format of Fluent Bit, no secrets."""

import io
import json
import logging
import re
import threading
from datetime import datetime

import pytest

from mip.logging_config import JsonFormatter, configure_logging, log_context, with_log_context

API = "/api/v1"


def _format(record_name="mip.test", msg="hello %s", args=("world",), level=logging.INFO, exc_info=None, **extra) -> dict:
    record = logging.LogRecord(record_name, level, __file__, 1, msg, args, exc_info)
    for key, value in extra.items():
        setattr(record, key, value)
    line = JsonFormatter().format(record)
    assert "\n" not in line, "one record is one line"
    return json.loads(line)


def test_a_record_is_json_with_the_fields_fluent_bit_reads():
    out = _format()
    assert out["message"] == "hello world"
    assert (out["level"], out["logger"]) == ("INFO", "mip.test")
    # Fluent Bit parses `time` with %Y-%m-%dT%H:%M:%S %z
    assert datetime.strptime(out["time"], "%Y-%m-%dT%H:%M:%S %z").utcoffset().total_seconds() == 0


def test_fields_passed_with_extra_are_in_the_line():
    out = _format(method="GET", status=200, duration_ms=3.5)
    assert (out["method"], out["status"], out["duration_ms"]) == ("GET", 200, 3.5)


def test_an_exception_stays_inside_one_record():
    try:
        raise ValueError("boom")
    except ValueError:
        import sys

        out = _format(level=logging.ERROR, exc_info=sys.exc_info())
    assert "ValueError: boom" in out["exception"]
    assert "Traceback" in out["exception"]  # the traceback is a field, not extra lines


def test_the_context_is_added_and_removed():
    with log_context(request_id="abc"):
        assert _format()["request_id"] == "abc"
        with log_context(analysis_id="a1"):
            inner = _format()
            assert (inner["request_id"], inner["analysis_id"]) == ("abc", "a1")
        assert "analysis_id" not in _format()
    assert "request_id" not in _format()


def test_a_job_started_in_a_thread_carries_its_id():
    seen: list[dict] = []

    @with_log_context("analysis_id")
    def job(analysis_id: str) -> None:
        seen.append(_format())

    t = threading.Thread(target=job, args=("run-7",))
    t.start()
    t.join()
    assert seen[0]["analysis_id"] == "run-7"
    assert job.__name__ == "job"  # the job runner logs failures by name


def test_non_serialisable_values_do_not_break_the_line():
    assert "object" in _format(thing=object())["thing"]


def test_the_format_is_chosen_by_configuration():
    root = logging.getLogger()
    before = root.handlers[:], root.level
    try:
        configure_logging("json", "warning")
        assert isinstance(root.handlers[0].formatter, JsonFormatter)
        assert root.level == logging.WARNING
        configure_logging("text", "INFO")
        assert not isinstance(root.handlers[0].formatter, JsonFormatter)
        assert len(root.handlers) == 1  # calling it again does not stack handlers
        assert logging.getLogger("uvicorn.access").propagate is False
    finally:
        root.handlers[:], root.level = before[0], before[1]


# --------------------------------------------------------------------------- the request line

@pytest.fixture
def json_lines():
    """What the API writes, as the platform would read it: parsed JSON lines."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    old_level = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    try:
        yield lambda: [json.loads(line) for line in stream.getvalue().splitlines() if line]
    finally:
        root.removeHandler(handler)
        root.setLevel(old_level)


def _app_lines(lines):  # not the lines of the test client (httpx), which sees the URL it was given
    return [x for x in lines if x["logger"].startswith("mip")]


def test_a_request_gets_an_id_that_is_sent_back_and_logged(client, json_lines):
    r = client.get(f"{API}/projects")
    rid = r.headers["x-request-id"]
    assert re.fullmatch(r"[0-9a-f]{32}", rid)
    line = [x for x in _app_lines(json_lines()) if x["logger"] == "mip.request" and x["path"] == f"{API}/projects"][-1]
    assert (line["method"], line["status"], line["request_id"]) == ("GET", 200, rid)
    assert line["duration_ms"] >= 0


def test_an_id_from_the_caller_is_kept_only_if_it_is_safe(client):
    assert client.get("/health", headers={"X-Request-ID": "trace-1.a_b"}).headers["x-request-id"] == "trace-1.a_b"
    bad = client.get("/health", headers={"X-Request-ID": "x y\"<script>"}).headers["x-request-id"]
    assert re.fullmatch(r"[0-9a-f]{32}", bad)


def test_the_query_string_is_never_logged(client, json_lines):
    client.get(f"{API}/projects?token=SECRET-VALUE&q=x")
    assert _app_lines(json_lines()), "the request was logged"
    assert "SECRET-VALUE" not in json.dumps(_app_lines(json_lines()))


def test_health_checks_are_logged_only_at_debug(client, json_lines):
    client.get("/health")
    health = [x for x in _app_lines(json_lines()) if x.get("path") == "/health"]
    assert [x["level"] for x in health] == ["DEBUG"]
