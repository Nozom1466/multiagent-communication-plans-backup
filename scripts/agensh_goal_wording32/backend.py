"""Reuse the frozen scorer; only the additional Qwen3-8B template differs."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.agensh_phase2 import models as original

BASE_RENDER = original.render
BASE_SPECS = original.local_specs


def specs():
    result = BASE_SPECS()
    result["qwen8"] = json.loads((ROOT / "experiments/agensh/goal_wording32/QWEN8.json").read_text())
    return result


def render(tokenizer, key, request):
    if key != "qwen8":
        return BASE_RENDER(tokenizer, key, request)
    options = request["options"]
    if not 1 <= len(options) <= 26 or len(set(options)) != len(options):
        raise ValueError("Invalid finite menu")
    menu = "\n".join(f"{chr(65+i)}. {v}" for i, v in enumerate(options))
    prompt = f"{request['prompt']}\n\nAvailable actions:\n{menu}\n\n{original.INSTRUCTION}"
    messages = [dict(role="system", content="You are making one decision in a simulated office task."),
                dict(role="user", content=prompt)]
    text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True,
                                         enable_thinking=False,
                                         strftime_now=original.SCENARIO_DATE.strftime)
    if not text.endswith("<think>\n\n</think>\n\n"):
        raise RuntimeError("Qwen3-8B non-thinking template not active")
    return text


class LocalChooser(original.LocalChooser):
    def __init__(self, keys):
        previous = original.local_specs
        original.local_specs = specs
        try:
            super().__init__(keys)
        finally:
            original.local_specs = previous

    def choose_batch(self, requests):
        previous = original.render
        original.render = render
        try:
            return super().choose_batch(requests)
        finally:
            original.render = previous
