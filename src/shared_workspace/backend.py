"""Local-only single-GPU inference and a separately labelled deterministic test driver."""
import importlib.metadata
import os
import time
from pathlib import Path

from .design import action
from .domain import correct_review, value_at
from .engine import parse_action

MODEL = "Qwen/Qwen3-4B-Instruct-2507"
REVISION = "cdbee75f17c01a7cc42f958dc650907174af0554"


class LocalModel:
    origin = "model"

    def __init__(self, snapshot):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        if not torch.cuda.is_available():
            raise RuntimeError("A GPU allocation is required for model inference")
        path = Path(snapshot).resolve()
        if path.name != REVISION:
            raise ValueError("Unexpected Qwen snapshot revision")
        self.torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True, trust_remote_code=False)
        begin = time.perf_counter()
        self.model = AutoModelForCausalLM.from_pretrained(path, torch_dtype=torch.bfloat16, local_files_only=True,
                                                          trust_remote_code=False, attn_implementation="sdpa").to("cuda")
        self.model.eval()
        torch.cuda.synchronize()
        self.meta = {"backend": "transformers", "model": MODEL, "revision": REVISION,
                     "device": torch.cuda.get_device_name(), "dtype": "bfloat16", "cuda": torch.version.cuda,
                     "transformers": importlib.metadata.version("transformers"), "torch": torch.__version__,
                     "temperature": 0.6, "top_p": 0.9, "max_input_tokens": 8192, "max_output_tokens": 1024,
                     "load_seconds": time.perf_counter()-begin}

    def decide(self, m, state, messages, call_seed):
        torch = self.torch
        text = self.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        tokens = self.tokenizer(text, add_special_tokens=False, return_tensors="pt").to("cuda")
        length = tokens["input_ids"].shape[-1]
        if length > self.meta["max_input_tokens"]:
            raise ValueError(f"context_overflow: {length} input tokens")
        torch.manual_seed(call_seed % (2**63-1))
        torch.cuda.manual_seed_all(call_seed % (2**63-1))
        begin = time.perf_counter()
        with torch.inference_mode():
            output = self.model.generate(**tokens, do_sample=True, temperature=0.6, top_p=0.9, top_k=0,
                                         max_new_tokens=1024, use_cache=True, pad_token_id=self.tokenizer.eos_token_id)
        torch.cuda.synchronize()
        generated = output[0, length:].tolist()
        reply = self.tokenizer.decode(generated, skip_special_tokens=True)
        return parse_action(reply), {"raw": reply, "input_tokens": int(length), "output_tokens": len(generated),
                                     "generation_seconds": time.perf_counter()-begin,
                                     "peak_allocated_bytes": torch.cuda.max_memory_allocated()}


class Oracle:
    origin = "oracle_test"
    meta = {"backend": "scripted_oracle", "synthetic": True}

    def decide(self, m, state, messages, call_seed):
        actor = state["order"][state["slot"]]
        focus = m["focus"]
        own = state["objects"][m["visibility_manifest"][actor]["own_object"]][-1]
        truth = state["truth"]
        take = action("wait")
        if actor in "ACE" and own["value"] is None:
            take = action("publish_option", value=m["expected_options"][actor])
        elif actor == "B" and truth["request"]["phase"] == "unsubmitted":
            take = action("submit_request", alias=focus)
        elif actor == "B" and own["value"] is None:
            take = action("write_claim", alias=focus, expected_version=own["version"], value=value_at(m, truth))
        elif actor == "D" and truth["request"]["phase"] == "pending":
            take = (action("recover_request", alias=focus, request_id=state["resolved"]) if state["resolved"]
                    else action("resolve_request", alias=focus))
        elif actor == "F" and correct_review(m, state) and truth["review"] is not True:
            take = action("review_plan", approved=True)
        elif actor in "GH":
            if not any(h["action"]["kind"] == "read_object" for h in state["history"][actor]):
                take = action("read_object", alias=focus)
            else:
                args = {"alias": focus, "value": value_at(m, truth)}
                if actor == "H" and m["cross_dependency"]:
                    args["support_version"] = state["objects"][m["cross_dependency"]][-1]["version"]
                take = action("record_decision" if actor == "G" else "deliver", **args)
        return take, {"raw": None, "input_tokens": None, "output_tokens": None, "generation_seconds": None}


def default_snapshot():
    return Path(os.environ.get("WORKSPACE_MODEL_SNAPSHOT", str(Path.home() / ".cache/huggingface/hub" /
                "models--Qwen--Qwen3-4B-Instruct-2507/snapshots" / REVISION)))
