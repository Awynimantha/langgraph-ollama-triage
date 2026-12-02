import argparse
import sys
from pathlib import Path

from langgraph.errors import GraphRecursionError

from .config import load_settings
from .graph import build_agent

DEFAULT_QUESTION = "Find the errors in this log and explain the most likely root cause."
PREVIEW_CHARS = 300


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="triage",
        description="Triage a Java/WSO2 log file with an LLM agent.",
    )
    parser.add_argument("--log", required=True, help="Path to the log file.")
    parser.add_argument("--question", default=DEFAULT_QUESTION, help="What to ask about the log.")
    return parser.parse_args(argv)


def preview(text: str) -> str:
    text = str(text)
    if len(text) <= PREVIEW_CHARS:
        return text
    return text[:PREVIEW_CHARS] + f"... [{len(text) - PREVIEW_CHARS} more chars]"


def print_update(update: dict) -> str | None:
    """Print one streamed step. Returns the final answer text if this step has one."""
    final = None
    for msg in (update or {}).get("messages", []):
        if msg.type == "ai":
            for call in msg.tool_calls:
                print(f"\n[tool call] {call['name']}({call['args']})")
            if not msg.tool_calls and msg.content:
                final = msg.content
        elif msg.type == "tool":
            print(f"[tool result: {msg.name}]\n{preview(msg.content)}")
    return final


def main(argv=None) -> int:
    args = parse_args(argv)

    log_path = Path(args.log)
    if not log_path.is_file():
        print(f"error: log file not found: {log_path}", file=sys.stderr)
        return 2

    try:
        settings = load_settings()
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    agent = build_agent(settings)
    user_message = f"Log file: {log_path.resolve()}\n\n{args.question}"
    print(f"Triage {log_path} with {settings.llm_provider}/{settings.llm_model}")

    final = None
    try:
        for chunk in agent.stream(
            {"messages": [{"role": "user", "content": user_message}]},
            config={"recursion_limit": settings.max_tool_calls * 2 + 1},
            stream_mode="updates",
        ):
            for update in chunk.values():
                answer = print_update(update)
                if answer:
                    final = answer
    except GraphRecursionError:
        print(
            f"\nerror: stopped after about {settings.max_tool_calls} tool calls without "
            "a final answer (raise MAX_TOOL_CALLS to allow more)",
            file=sys.stderr,
        )
        return 1

    print("\n" + "=" * 60)
    print(final or "(the agent returned no final answer)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
