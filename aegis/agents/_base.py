import os

from agentcore.agent import Agent
from agentcore.prompts import Prompt

PROMPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "prompts")


class AegisAgent(Agent):
    def __init__(self):
        self.prompt = Prompt.load(PROMPTS, self.name)

    def task_text(self, ctx):
        return (f"System id: {ctx.subject}. Do your job for this system using only your tools, then return the JSON "
                f"your output schema asks for.")


def need(ctx, tool):
    """Evidence an agent's checks rely on. Missing = the agent skipped a required look."""
    if tool not in ctx.evidence:
        return None
    return ctx.evidence[tool]
