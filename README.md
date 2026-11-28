# langgraph-ollama-triage

An **AI agent** that triages Java / WSO2 product logs and stack traces.
Built with [LangGraph](https://langchain-ai.github.io/langgraph/) for the agent loop. The model is pluggable: [Groq](https://groq.com) (free hosted tier) by default, or [Ollama](https://ollama.com) for a model that runs entirely on your machine.

Give it a log file or a stack trace, and the agent will:

1. **Find** the relevant error and its stack trace in the log
2. **Locate** the classes in the trace inside a local source checkout
3. **Read** the relevant source and docs
4. **Explain** the likely root cause — as a hypothesis with the evidence it used — and suggest next steps

> **Status:** 🚧 Early development / learning project. See the [Roadmap](#roadmap).

---

## Why

- **Pluggable model** — one setting switches between a free hosted model (Groq) and a fully local one (Ollama). The tools and agent loop stay the same.
- **Private when local** — with Ollama, logs and configs never leave your machine. With Groq, only use synthetic or sanitized inputs (see [Data privacy](#data-privacy)).
- **Explicit control flow** — LangGraph models the agent as a graph (model → tools → model …), so every step can be inspected, tested and interrupted.
- **Learning by building** — a small, readable codebase covering the core agent concepts: the ReAct loop, tool design, state, memory and human-in-the-loop.

---

## How it works

```
                ┌──────────────────────────────┐
  user input ─► │  agent (LLM: Groq / Ollama)  │ ◄──────────────┐
 (log / trace)  │  decides: answer or call tool│                │
                └──────────────┬───────────────┘                │
                               │ tool call                      │ tool result
                               ▼                                │
                ┌──────────────────────────────┐                │
                │  tools                       │ ───────────────┘
                │  • read_log / grep_log       │
                │  • find_class / read_source  │
                │  • search_docs               │
                └──────────────────────────────┘
                               │ no more tool calls
                               ▼
                     triage report (cause, evidence,
                     confidence, next steps)
```

| Component | Location | Purpose |
|---|---|---|
| Graph | `src/triage_agent/graph.py` | Builds the LangGraph state machine (agent node ↔ tool node loop) |
| State | `src/triage_agent/state.py` | Conversation messages and working data passed between nodes |
| Prompts | `src/triage_agent/prompts.py` | System prompt that defines the triage behaviour and report format |
| Tools | `src/triage_agent/tools/` | Functions the model can call: logs, source code, docs |
| LLM | `src/triage_agent/llm.py` | Builds the chat model for the configured provider (Groq or Ollama) |
| Config | `src/triage_agent/config.py` | Provider, model, API key, workspace paths (from `.env`) |
| CLI | `src/triage_agent/main.py` | Entry point: `triage --log <file>` / `triage --trace <file>` |

---

## Tech stack

| | |
|---|---|
| Agent framework | [LangGraph](https://langchain-ai.github.io/langgraph/) + [`langchain`](https://docs.langchain.com/oss/python/langchain/agents) (`create_agent`) |
| LLM provider (default) | [Groq](https://console.groq.com/docs/overview) — free tier, hosted open models with tool calling |
| LLM provider (optional) | [Ollama](https://ollama.com) — local |
| LLM integration | [`langchain-groq`](https://docs.langchain.com/oss/python/integrations/chat/groq) (`ChatGroq`) / [`langchain-ollama`](https://docs.langchain.com/oss/python/integrations/chat/ollama) (`ChatOllama`) |
| Language | Python 3.11+ (3.12 recommended) |
| Tests | pytest |

---

## Prerequisites

1. **Python 3.11+** (3.12 recommended — very new Python versions may lack wheels for some dependencies)
2. **One LLM provider:**
   - **Groq (default):** a free API key from [console.groq.com](https://console.groq.com). Pick a model that **supports tool use** — see [Groq models](https://console.groq.com/docs/models) and [Groq tool use](https://console.groq.com/docs/tool-use).
   - **Ollama (optional, local):** install from the [Ollama repo](https://github.com/ollama/ollama) and pull a tool-calling model from [ollama.com/search?c=tools](https://ollama.com/search?c=tools), e.g. `ollama pull qwen2.5:7b`.
3. *(Optional)* A local checkout of the source code you want the agent to trace into, placed under `workspace/repos/`.

---

## Quick start

```bash
# 1. Clone
git clone https://github.com/Awynimantha/langgraph-ollama-triage.git
cd langgraph-ollama-triage

# 2. Create a virtual environment and install
python3.12 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# 3. Configure
cp .env.example .env               # then set GROQ_API_KEY (and model / paths if needed)

# 4. Run against a sample
triage --log samples/logs/sample-error.log
```

To use a local model instead, set `LLM_PROVIDER=ollama` and `LLM_MODEL=qwen2.5:7b` in `.env`, and make sure Ollama is running.

---

## Configuration

All settings come from environment variables (or a `.env` file). See [`.env.example`](.env.example).

| Variable | Default | Description |
|---|---|---|
| `LLM_PROVIDER` | `groq` | `groq` or `ollama` |
| `LLM_MODEL` | `llama-3.3-70b-versatile` | Model name for the provider (must support tool calling). Check [Groq models](https://console.groq.com/docs/models) for current IDs |
| `LLM_TEMPERATURE` | `0` | Keep low for consistent analysis |
| `GROQ_API_KEY` | — | Groq API key. Required when `LLM_PROVIDER=groq`. **Never commit it** — keep it in `.env` only |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama server URL. Used only when `LLM_PROVIDER=ollama` |
| `WORKSPACE_DIR` | `./workspace` | Root for local logs, repos and docs |
| `SOURCE_DIR` | `./workspace/repos` | Source checkouts the agent can search |
| `DOCS_DIR` | `./workspace/docs` | Markdown docs the agent can search |
| `MAX_TOOL_CALLS` | `15` | Safety limit on agent loop iterations |

> **Groq free-tier limits:** the free tier is rate-limited per minute and per day, and the **tokens-per-minute** cap is usually the first one you hit, because tool results (log lines, source code) go back into the prompt. Keep tool output small, and lower `MAX_TOOL_CALLS` while developing. Check your current limits at [console.groq.com/docs/rate-limits](https://console.groq.com/docs/rate-limits).

---

## Project structure

Planned layout (files are added as each roadmap step is implemented):

```
langgraph-ollama-triage/
├── README.md
├── pyproject.toml             # dependencies and the `triage` CLI entry point
├── .env.example               # sample configuration (no real keys)
├── .gitignore                 # ignores .env, .venv/, workspace/
├── docs/
│   └── architecture.md        # design notes and decisions
├── samples/                   # SANITIZED example inputs only
│   ├── logs/
│   │   └── sample-error.log
│   └── stacktraces/
├── src/
│   └── triage_agent/
│       ├── __init__.py
│       ├── main.py            # CLI
│       ├── config.py          # settings
│       ├── llm.py             # chat model factory (Groq / Ollama)
│       ├── state.py           # graph state
│       ├── prompts.py         # system prompt
│       ├── graph.py           # LangGraph wiring
│       └── tools/
│           ├── __init__.py    # exports ALL_TOOLS
│           ├── logs.py        # read_log, grep_log, extract_stacktraces
│           ├── source.py      # find_class, read_source
│           └── docs.py        # search_docs
├── tests/
│   └── test_tools.py
└── workspace/                 # local-only, git-ignored (logs, repos, docs)
```

---

## Tools

| Tool | Signature | What it does |
|---|---|---|
| `read_log` | `read_log(path, start_line=0, max_lines=200)` | Reads a window of a log file |
| `grep_log` | `grep_log(path, pattern, context=5)` | Finds lines matching a regex, with surrounding context |
| `extract_stacktraces` | `extract_stacktraces(path)` | Pulls out `Exception` / `Caused by` blocks |
| `find_class` | `find_class(fqcn)` | Locates a Java class file under `SOURCE_DIR` |
| `read_source` | `read_source(path, line, context=40)` | Reads source around a line number from a stack frame |
| `search_docs` | `search_docs(query)` | Keyword search over markdown files under `DOCS_DIR` |

Tool design guidelines used in this project:
- Small, single-purpose tools with **clear names and descriptions** — the model picks tools based on these.
- **Bounded output** (line windows, max matches) to keep the model's context small — this also keeps token usage within free-tier limits.
- **Read-only.** Any future "write" action must go through a human-approval step.

---

## Roadmap

- [ ] **v0.1** — ReAct loop with `create_agent` on Groq, log tools, CLI
- [ ] **v0.2** — Source tools: map stack frames → local source files
- [ ] **v0.3** — Custom `StateGraph` (explicit nodes: extract → locate → analyse → report)
- [ ] **v0.4** — Docs search tool + structured triage report (cause / evidence / confidence / next steps)
- [ ] **v0.5** — Human-in-the-loop approval and checkpointing (pause / resume)
- [ ] **v0.6** — Load tools from MCP servers via `langchain-mcp-adapters`
- [ ] **v0.7** — Evaluation set: sample logs + expected findings, to compare models (Groq vs Ollama) and prompts

---

## Data privacy

With the default Groq provider, **everything the agent reads is sent to a hosted model** — log lines, stack traces and source snippets all go into the prompt.

- ❌ **Never send real customer logs, configs, hostnames, IPs, credentials or tokens to a hosted model.** Use synthetic or sanitized inputs only. Real data needs the local Ollama provider (and your organisation's approval).
- ❌ **Never commit real customer data or API keys** (`.env` is git-ignored).
- ✅ Keep real inputs under `workspace/` — it is git-ignored.
- ✅ Only commit **sanitized** examples under `samples/` (replace emails, IPs, hostnames, secrets with placeholders such as `[EMAIL]`, `[IP]`, `[REDACTED]`).

---

## Learning references

- Anthropic — [Building Effective Agents](https://www.anthropic.com/research/building-effective-agents)
- Anthropic — [Writing effective tools for agents](https://www.anthropic.com/engineering/writing-tools-for-agents)
- Lilian Weng — [LLM Powered Autonomous Agents](https://lilianweng.github.io/posts/2023-06-23-agent/)
- [ReAct: Synergizing Reasoning and Acting in Language Models](https://arxiv.org/abs/2210.03629)
- [12-Factor Agents](https://github.com/humanlayer/12-factor-agents)
- [Hugging Face Agents Course](https://huggingface.co/learn/agents-course)
- [LangChain Academy — Introduction to LangGraph](https://academy.langchain.com)
- [LangChain — Agents (`create_agent`)](https://docs.langchain.com/oss/python/langchain/agents)
- [LangGraph v1 migration](https://docs.langchain.com/oss/python/migrate/langgraph-v1) — why `create_react_agent` became `create_agent`
- [Groq — Tool use](https://console.groq.com/docs/tool-use)
- [Model Context Protocol](https://modelcontextprotocol.io)

---

## License

TBD.
