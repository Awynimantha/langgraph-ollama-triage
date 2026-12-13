import re
from pathlib import Path

from langchain_core.tools import tool

MAX_READ_LINES = 80
MAX_LINE_CHARS = 500

# "org.foo.BarException: message", optionally prefixed by "Caused by: " / "Suppressed: "
EXCEPTION_RE = re.compile(
    r"^\s*(?P<prefix>Caused by: |Suppressed: )?"
    r"(?P<cls>(?:[A-Za-z_$][\w$]*\.)+[A-Z][\w$]*(?:Exception|Error|Throwable))"
    r"(?::\s?(?P<msg>.*))?$"
)
# "\tat org.foo.Bar.method(Bar.java:42)"
FRAME_RE = re.compile(r"^\s+at\s+(?P<frame>\S+\(.*\))\s*$")
# "\t... 5 more"
MORE_RE = re.compile(r"^\s+\.\.\. \d+ more\s*$")


def _clip(line: str) -> str:
    line = line.rstrip()
    if len(line) > MAX_LINE_CHARS:
        return line[:MAX_LINE_CHARS] + " ...[truncated]"
    return line


@tool(parse_docstring=True)
def grep_log(path: str, pattern: str, max_matches: int = 20) -> str:
    """Search a log file for lines matching a regex.

    Use this first to locate errors, exceptions, or keywords in a log.

    Args:
        path: Path to the log file.
        pattern: Python regex, case-sensitive (e.g. "ERROR|Exception").
        max_matches: Maximum number of matching lines to return.

    Returns:
        Matching lines formatted as "<line_no>: <text>", or a message
        starting with "error:" if the file or pattern is invalid.
    """
    if not Path(path).is_file():
        return f"error: file not found: {path}"
    if max_matches < 1:
        return "error: max_matches must be at least 1"
    try:
        regex = re.compile(pattern)
    except re.error as e:
        return f"error: invalid regex: {e}"

    results = []
    total = 0
    with open(path, encoding="utf-8", errors="replace") as f:
        for line_no, line in enumerate(f, start=1):
            if regex.search(line):
                total += 1
                if len(results) < max_matches:
                    results.append(f"{line_no}: {_clip(line)}")

    if total == 0:
        return f"no matches for '{pattern}'"

    output = "\n".join(results)
    if total > len(results):
        output += f"\n... {total - len(results)} more matches not shown"
    return output


@tool(parse_docstring=True)
def read_log(path: str, start_line: int, end_line: int) -> str:
    """Read a range of lines from a log file, with line numbers.

    Use this to see the context around a line found by grep_log
    (e.g. the lines before an ERROR). Do not use grep_log to read files.
    At most 80 lines are returned per call.

    Args:
        path: Path to the log file.
        start_line: First line to read (1-based, inclusive).
        end_line: Last line to read (inclusive).

    Returns:
        Lines formatted as "<line_no>: <text>", or a message starting
        with "error:" if the file or range is invalid.
    """
    if not Path(path).is_file():
        return f"error: file not found: {path}"
    if start_line < 1:
        return "error: start_line must be at least 1"
    if end_line < start_line:
        return "error: end_line must be >= start_line"

    capped_end = min(end_line, start_line + MAX_READ_LINES - 1)
    results = []
    total_lines = 0
    with open(path, encoding="utf-8", errors="replace") as f:
        for line_no, line in enumerate(f, start=1):
            total_lines = line_no
            if start_line <= line_no <= capped_end:
                results.append(f"{line_no}: {_clip(line)}")

    if start_line > total_lines:
        return f"error: start_line {start_line} is past the end of the file ({total_lines} lines)"

    output = "\n".join(results)
    if capped_end < end_line and capped_end < total_lines:
        output += (
            f"\n... capped at {MAX_READ_LINES} lines; "
            f"call again with start_line={capped_end + 1} to continue"
        )
    return output


def _parse_traces(lines: list[str]) -> list[dict]:
    """Group log lines into Java stack traces (exception + frames + causes)."""
    traces = []
    current = None
    for line_no, line in enumerate(lines, start=1):
        exc = EXCEPTION_RE.match(line)
        if exc:
            entry = {
                "line": line_no,
                "cls": exc["cls"],
                "msg": (exc["msg"] or "").strip(),
                "frames": [],
            }
            if exc["prefix"] and current is not None:
                current["chain"].append(entry)
            else:
                current = {"start": line_no, "end": line_no, "chain": [entry]}
                traces.append(current)
            continue
        if current is None:
            continue
        frame = FRAME_RE.match(line)
        if frame:
            current["chain"][-1]["frames"].append((line_no, frame["frame"]))
            current["end"] = line_no
        elif MORE_RE.match(line):
            current["end"] = line_no
        else:
            current = None  # any other line ends the trace
    return traces


def _signature(trace: dict) -> tuple:
    return tuple(
        (e["cls"], e["frames"][0][1] if e["frames"] else None) for e in trace["chain"]
    )


@tool(parse_docstring=True)
def extract_stacktraces(path: str, max_traces: int = 5, max_frames: int = 3) -> str:
    """Extract Java stack traces from a log file as a compact summary.

    For each distinct trace, shows the exception, its "Caused by" chain,
    and the top frames of each exception, with line numbers. Identical
    traces are reported once with the lines where they repeat. The last
    "Caused by" is usually the deepest (root) exception.

    Args:
        path: Path to the log file.
        max_traces: Maximum number of distinct traces to return.
        max_frames: Maximum frames to show per exception in the chain.

    Returns:
        A summary of each trace, "no stack traces found", or a message
        starting with "error:" if the file or arguments are invalid.
    """
    if not Path(path).is_file():
        return f"error: file not found: {path}"
    if max_traces < 1 or max_frames < 1:
        return "error: max_traces and max_frames must be at least 1"

    with open(path, encoding="utf-8", errors="replace") as f:
        traces = _parse_traces(f.readlines())
    if not traces:
        return "no stack traces found"

    # Deduplicate: same exception chain and same top frames -> one entry.
    distinct: dict[tuple, list[dict]] = {}
    for trace in traces:
        distinct.setdefault(_signature(trace), []).append(trace)

    blocks = []
    for i, group in enumerate(list(distinct.values())[:max_traces], start=1):
        first = group[0]
        out = [f"Trace {i} (lines {first['start']}-{first['end']})"]
        if len(group) > 1:
            out[0] += f", repeated at lines {', '.join(str(t['start']) for t in group[1:])}"
        for depth, exc in enumerate(first["chain"]):
            label = "" if depth == 0 else "Caused by "
            msg = f": {_clip(exc['msg'])}" if exc["msg"] else ""
            out.append(f"  {label}[line {exc['line']}] {exc['cls']}{msg}")
            for line_no, frame in exc["frames"][:max_frames]:
                out.append(f"      at {frame}  [line {line_no}]")
            hidden = len(exc["frames"]) - max_frames
            if hidden > 0:
                out.append(f"      ... {hidden} more frames")
        root = first["chain"][-1]
        out.append(f"  Root exception: {root['cls']} (line {root['line']})")
        blocks.append("\n".join(out))

    output = "\n\n".join(blocks)
    if len(distinct) > max_traces:
        output += f"\n\n... {len(distinct) - max_traces} more distinct traces not shown"
    return output
