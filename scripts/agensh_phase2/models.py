"""Local multi-model inference for private, finite action menus.

The caller owns observations, menu order and the environment. Each model sees only
one actor's observation per request. Batch routing and scoring never inspect case
outcomes. No tool execution or free-text message generation occurs in this layer.
"""
from collections import defaultdict
from datetime import date
import hashlib
import json
import math
import os
from pathlib import Path
import string
import time

MODEL_REGISTRY = Path(__file__).with_name("MODELS.json")
INSTRUCTION = "Choose exactly one of the available actions. Reply with its letter only."
SCENARIO_DATE = date(2026, 11, 24)
BATCH_ROWS = 8
BUCKET_TOKENS = 128


def local_specs():
    return json.loads(MODEL_REGISTRY.read_text())


def render(tokenizer, key, request):
    options = request["options"]
    if not 1 <= len(options) <= len(string.ascii_uppercase):
        raise ValueError("Expected 1 to 26 menu options")
    if any(not isinstance(v, str) or not v.strip() for v in options):
        raise ValueError("Menu contains an empty or nontext option")
    if len(set(options)) != len(options):
        raise ValueError("Duplicate options")
    menu = "\n".join(f"{letter}. {option}" for letter, option in zip(string.ascii_uppercase, options))
    prompt = f"{request['prompt']}\n\nAvailable actions:\n{menu}\n\n{INSTRUCTION}"
    system = "You are making one decision in a simulated office task."
    if key == "smol":
        system += " /no_think"
    messages = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
    # Granite and SmolLM insert a date using this official template helper.
    # Fix the simulated calendar so resumed jobs render identical observations.
    text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True,
                                         strftime_now=SCENARIO_DATE.strftime)
    if key == "smol" and not text.endswith("<think>\n\n</think>\n"):
        raise RuntimeError("SmolLM3 non-reasoning template was not activated")
    return text


def letter_token_ids(tokenizer):
    """Keep the possible single-token literal answer, with or without a leading space."""
    output = []
    vocab = tokenizer.get_vocab()
    for letter in string.ascii_uppercase:
        ids = set()
        for surface in (letter, " " + letter):
            seq = tokenizer.encode(surface, add_special_tokens=False)
            if len(seq) == 1:
                ids.add(seq[0])
        for surface in (letter, "Ġ" + letter, "▁" + letter):
            if surface in vocab:
                ids.add(vocab[surface])
        valid = sorted(i for i in ids if tokenizer.decode([i]).strip() == letter)
        if not valid:
            raise ValueError(f"No single token for answer {letter}")
        output.append(valid)
    if len({i for group in output for i in group}) != sum(map(len, output)):
        raise ValueError("Answer token IDs overlap")
    return output


class LocalChooser:
    """Load the requested BF16 checkpoints on one GPU and route actor batches."""
    def __init__(self, model_keys):
        os.environ["CUBLAS_WORKSPACE_CONFIG"] = ":4096:8"
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.torch = torch
        self.specs = local_specs()
        self.keys = tuple(sorted(set(model_keys)))
        if not self.keys or not set(self.keys) <= self.specs.keys():
            raise ValueError(f"Unknown or empty model cohort {self.keys}")
        if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
            raise RuntimeError("A CUDA GPU supporting BF16 is required")
        torch.use_deterministic_algorithms(True)
        self.models, self.tokenizers, self.labels = {}, {}, {}
        self.load_seconds = {}
        for key in self.keys:
            start = time.monotonic()
            path = self.specs[key]["path"]
            tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True, trust_remote_code=False)
            tokenizer.padding_side = "left"
            if tokenizer.pad_token_id is None:
                tokenizer.pad_token = tokenizer.eos_token
            if not tokenizer.chat_template or tokenizer.pad_token_id is None:
                raise ValueError(f"Missing native template or padding for {key}")
            model = AutoModelForCausalLM.from_pretrained(
                path, local_files_only=True, trust_remote_code=False, dtype=torch.bfloat16,
                device_map={"": "cuda:0"}, attn_implementation="sdpa",
            ).eval()
            self.models[key], self.tokenizers[key] = model, tokenizer
            labels = letter_token_ids(tokenizer)
            # Duplicate the first token in short groups to make a rectangular gather.
            width = max(map(len, labels))
            self.labels[key] = torch.tensor([g+[g[0]]*(width-len(g)) for g in labels], device="cuda")
            self.load_seconds[key] = round(time.monotonic()-start, 3)

    def choose_batch(self, requests):
        groups = defaultdict(list)
        for index, request in enumerate(requests):
            key = request["model"]
            if key not in self.models:
                raise ValueError(f"No loaded model for {key}")
            groups[key].append(index)
        output = [None] * len(requests)
        with self.torch.inference_mode():
            for key, indices in groups.items():
                tokenizer = self.tokenizers[key]
                texts = [render(tokenizer, key, requests[i]) for i in indices]
                tokens = tokenizer(texts, padding=False, add_special_tokens=False)["input_ids"]
                buckets = defaultdict(list)
                for i, text, ids in zip(indices, texts, tokens):
                    if len(ids) >= 8192:
                        raise ValueError("Observation exceeds the 8,191-token study maximum")
                    # Always include left padding so all batches use the same SDPA mask path.
                    width = (len(ids)//BUCKET_TOKENS + 1)*BUCKET_TOKENS
                    buckets[width].append((i, text, ids))
                for width, members in buckets.items():
                    for start in range(0, len(members), BATCH_ROWS):
                        batch = members[start:start+BATCH_ROWS]
                        answers = self._score(key, tokenizer, width, batch)
                        for (i, text, ids), answer in zip(batch, answers):
                            valid = answer[:len(requests[i]["options"])]
                            if not all(map(math.isfinite, valid)):
                                raise ArithmeticError(f"Nonfinite model scores in {key}")
                            output[i] = {
                                "model": key, "choice": max(range(len(valid)), key=valid.__getitem__),
                                "scores": valid, "prompt_tokens": len(ids),
                                "prompt_sha256": hashlib.sha256(text.encode()).hexdigest(),
                            }
        return output

    def _score(self, key, tokenizer, width, batch):
        # Fixed row count and aligned token slots avoid changing kernel geometry
        # when other cases in this shard have different observations. Dummy rows
        # contain one valid token for the attention mask and are never returned.
        pad = tokenizer.pad_token_id
        dummy = [pad] * (width-1) + [tokenizer.eos_token_id]
        ids = [([pad] * (width-len(row)) + row) for _, _, row in batch]
        mask = [([0] * (width-len(row)) + [1]*len(row)) for _, _, row in batch]
        ids.extend([dummy] * (BATCH_ROWS-len(batch)))
        mask.extend([[0] * (width-1) + [1]] * (BATCH_ROWS-len(batch)))
        token_ids = self.torch.tensor(ids, device="cuda")
        attention = self.torch.tensor(mask, device="cuda")
        positions = (attention.cumsum(-1)-1).clamp_min(0)
        logits = self.models[key](input_ids=token_ids, attention_mask=attention,
                                 position_ids=positions, use_cache=False,
                                 logits_to_keep=1).logits[:, -1, :]
        return logits[:len(batch), self.labels[key]].amax(dim=2).float().cpu().tolist()
