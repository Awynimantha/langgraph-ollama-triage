from pathlib import Path

import pytest

from triage_agent.tools import ALL_TOOLS
from triage_agent.tools.logs import (
    MAX_LINE_CHARS,
    MAX_READ_LINES,
    extract_stacktraces,
    grep_log,
    read_log,
)

SAMPLE = str(Path(__file__).parent.parent / "samples" / "logs" / "sample-error.log")


@pytest.fixture
def make_log(tmp_path):
    """Write lines to a temp log file and return its path as a string."""

    def _make(lines: list[str]) -> str:
        path = tmp_path / "test.log"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return str(path)

    return _make


# ---------- registration ----------

def test_all_tools_registered():
    names = {t.name for t in ALL_TOOLS}
    assert names == {"grep_log", "read_log", "extract_stacktraces"}


# ---------- grep_log ----------

def test_grep_finds_error_lines_in_sample():
    out = grep_log.invoke({"path": SAMPLE, "pattern": "ERROR"})
    lines = out.splitlines()
    assert [line.split(":", 1)[0] for line in lines] == ["13", "34"]


def test_grep_no_match():
    out = grep_log.invoke({"path": SAMPLE, "pattern": "FATAL"})
    assert out == "no matches for 'FATAL'"


def test_grep_missing_file():
    out = grep_log.invoke({"path": "/nope/missing.log", "pattern": "ERROR"})
    assert out.startswith("error: file not found")


def test_grep_invalid_regex():
    out = grep_log.invoke({"path": SAMPLE, "pattern": "["})
    assert out.startswith("error: invalid regex")


def test_grep_truncates_to_max_matches():
    out = grep_log.invoke({"path": SAMPLE, "pattern": "ERROR", "max_matches": 1})
    lines = out.splitlines()
    assert len(lines) == 2
    assert lines[0].startswith("13: ")
    assert lines[1] == "... 1 more matches not shown"


def test_grep_rejects_max_matches_below_one():
    out = grep_log.invoke({"path": SAMPLE, "pattern": "ERROR", "max_matches": 0})
    assert out.startswith("error: max_matches")


def test_grep_clips_long_lines(make_log):
    path = make_log(["ERROR " + "x" * 2000])
    out = grep_log.invoke({"path": path, "pattern": "ERROR"})
    assert out.endswith("...[truncated]")
    assert len(out) < MAX_LINE_CHARS + 50


# ---------- read_log ----------

def test_read_returns_numbered_range():
    out = read_log.invoke({"path": SAMPLE, "start_line": 11, "end_line": 13})
    lines = out.splitlines()
    assert len(lines) == 3
    assert lines[0].startswith("11: ") and "WARN" in lines[0]
    assert lines[2].startswith("13: ") and "ERROR" in lines[2]


def test_read_end_past_eof_returns_rest_without_note():
    out = read_log.invoke({"path": SAMPLE, "start_line": 38, "end_line": 100})
    lines = out.splitlines()
    assert [line.split(":", 1)[0] for line in lines] == ["38", "39"]


def test_read_caps_at_max_lines(make_log):
    path = make_log([f"line {i}" for i in range(1, 201)])
    out = read_log.invoke({"path": path, "start_line": 1, "end_line": 200})
    lines = out.splitlines()
    assert len(lines) == MAX_READ_LINES + 1
    assert lines[-2].startswith(f"{MAX_READ_LINES}: ")
    assert f"start_line={MAX_READ_LINES + 1}" in lines[-1]


def test_read_missing_file():
    out = read_log.invoke({"path": "/nope/missing.log", "start_line": 1, "end_line": 5})
    assert out.startswith("error: file not found")


@pytest.mark.parametrize(
    "start, end, expected",
    [
        (0, 5, "error: start_line must be at least 1"),
        (10, 5, "error: end_line must be >= start_line"),
        (50, 60, "error: start_line 50 is past the end of the file (39 lines)"),
    ],
)
def test_read_invalid_ranges(start, end, expected):
    out = read_log.invoke({"path": SAMPLE, "start_line": start, "end_line": end})
    assert out == expected


# ---------- extract_stacktraces ----------

def test_extract_sample_chain_and_root():
    out = extract_stacktraces.invoke({"path": SAMPLE})
    trace1 = out.split("\n\n")[0]
    assert trace1.startswith("Trace 1 (lines 14-29)")
    assert "[line 14] org.wso2.carbon.identity.oauth2.IdentityOAuth2Exception" in trace1
    assert "Caused by [line 21]" in trace1
    assert "Caused by [line 26] java.lang.NullPointerException" in trace1
    assert "Root exception: java.lang.NullPointerException (line 26)" in trace1
    assert "... 3 more frames" in trace1  # top exception has 6 frames, 3 shown


def test_extract_sample_truncated_repeat_is_separate_trace():
    out = extract_stacktraces.invoke({"path": SAMPLE})
    assert "Trace 2 (lines 35-38)" in out
    assert "Trace 3" not in out


def test_extract_dedupes_identical_traces(make_log):
    trace = [
        "java.lang.IllegalStateException: boom",
        "\tat com.example.Foo.run(Foo.java:10)",
        "\tat com.example.Main.main(Main.java:5)",
    ]
    path = make_log(["INFO start", *trace, "INFO middle", *trace, "INFO end"])
    out = extract_stacktraces.invoke({"path": path})
    assert out.startswith("Trace 1 (lines 2-4), repeated at lines 6")
    assert "Trace 2" not in out


def test_extract_limits_traces(make_log):
    lines = []
    for i in range(3):
        lines += [f"com.example.E{i}Exception: e{i}", f"\tat com.example.C{i}.m(C{i}.java:1)", "INFO"]
    path = make_log(lines)
    out = extract_stacktraces.invoke({"path": path, "max_traces": 1})
    assert "Trace 1" in out and "Trace 2" not in out
    assert out.endswith("... 2 more distinct traces not shown")


def test_extract_no_traces(make_log):
    path = make_log(["INFO all good", "WARN something odd"])
    assert extract_stacktraces.invoke({"path": path}) == "no stack traces found"


def test_extract_invalid_args():
    out = extract_stacktraces.invoke({"path": SAMPLE, "max_frames": 0})
    assert out.startswith("error:")
    out = extract_stacktraces.invoke({"path": "/nope/missing.log"})
    assert out.startswith("error: file not found")
