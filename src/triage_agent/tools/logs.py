import re
from pathlib import Path

from langchain_core.tools import tool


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
                    results.append(f"{line_no}: {line.rstrip()}")

    if total == 0:
        return f"no matches for '{pattern}'"

    output = "\n".join(results)
    if total > len(results):
        output += f"\n... {total - len(results)} more matches not shown"
    return output
