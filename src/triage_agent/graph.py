from langchain.agents import create_agent

from .config import Settings
from .llm import get_llm
from .prompts import SYSTEM_PROMPT
from .tools import ALL_TOOLS


def build_agent(settings: Settings):
    """Build the triage agent: the LLM plus the log tools in a ReAct loop.

    create_agent runs the loop itself: the model asks for a tool, the tool
    runs, its output goes back to the model, until the model gives a final
    answer with no tool calls.
    """
    return create_agent(
        get_llm(settings),
        tools=ALL_TOOLS,
        system_prompt=SYSTEM_PROMPT,
    )
