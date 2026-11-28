"""Check locally rendered owner prompts against genuine selected control inputs."""
from importlib.metadata import version
import json

from transformers import AutoTokenizer

from review_design import (BASELINE, LOG_BOUNDARY, OUT, PROTOCOL_TEXT, contracts,
                           read, require, sha, verify_goals)
from serving import ALIASES, PHI_TEMPLATE, REGISTRY, SAMPLING, command, save


def control_inputs():
    reference, _ = contracts()
    selected = {}
    pilots_rejected = {}
    manifest = read(OUT / "manifest.json")
    for c in manifest["pilot_cases"] + manifest["cases"]:
        key = f"{c['world']}/{c['seed']}"
        pilot = c in manifest["pilot_cases"]
        if not pilot and key in selected:
            continue
        folder = BASELINE / ("pilot" if pilot else "main") / c["id"]
        marker = folder / "DONE.json"
        if not marker.is_file():
            continue
        done = read(marker)
        attempt = folder / done["attempt"]
        if pilot:
            try:
                verify_goals(attempt)
            except ValueError as error:
                expected = "Private prompt/menu/role/model mismatch: " + c["focal"]
                require(str(error) == expected, "Expected the unmodified owner to be detected")
                pilots_rejected[c["id"]] = c["focal"]
            else:
                raise ValueError("An unmodified 32-seat pilot passed as a review team")
        if key in selected:
            continue
        events = attempt / "events.jsonl"
        require(sha(events) == done["files"]["events.jsonl"], "Control event hash mismatch")
        with events.open() as stream:
            owner_inputs = [e["messages"] for e in map(json.loads, stream)
                            if e["kind"] == "input" and e["role"] == c["focal"]]
        contract = reference[key]["workers"][c["focal"]]
        require(bool(owner_inputs) and contract["job"] == "B", "Missing owner inputs")
        selected[key] = (c["id"], done["files"]["events.jsonl"], contract, owner_inputs)
    require(set(selected) == set(reference) and len(pilots_rejected) == 4, "Incomplete checks")
    return selected, pilots_rejected


def main():
    cases, negative_checks = control_inputs()
    models = read(REGISTRY)
    result = {}
    for key in ALIASES:
        args = command(key, models[key], 1)
        context = int(args[args.index("--max-model-len")+1])
        tokenizer = AutoTokenizer.from_pretrained(args[2], local_files_only=True)
        overrides = {"chat_template": PHI_TEMPLATE.read_text()} if key == "phi" else {}
        if key == "smol":
            overrides["enable_thinking"] = False
        total = max_tokens = 0
        added_tokens = []
        for _, _, contract, inputs in cases.values():
            prefix = contract["assignment"]
            for messages in inputs:
                original = messages[1]["content"]
                require(original.startswith(prefix + LOG_BOUNDARY), "Unexpected control prefix")
                altered = [messages[0], {**messages[1], "content": prefix + "\n" + PROTOCOL_TEXT + original[len(prefix):]}]
                kwargs = dict(tools=contract["tools"], add_generation_prompt=True, **overrides)
                base = tokenizer.apply_chat_template(messages, tokenize=False, **kwargs)
                review = tokenizer.apply_chat_template(altered, tokenize=False, **kwargs)
                require(review.count(PROTOCOL_TEXT) == 1 and
                        review.replace("\n" + PROTOCOL_TEXT, "", 1) == base,
                        f"{key} failed the private goal render check")
                length = len(tokenizer.encode(review, add_special_tokens=False))
                added_tokens.append(length - len(tokenizer.encode(base, add_special_tokens=False)))
                require(length + SAMPLING["max_tokens"] <= context, f"{key} context overflow")
                max_tokens = max(max_tokens, length)
                total += 1
        result[key] = dict(inputs_per_arm=total, max_review_prompt_tokens=max_tokens,
                           context_tokens=context, reserved_output_tokens=SAMPLING["max_tokens"],
                           min_spare_tokens=context-max_tokens-SAMPLING["max_tokens"],
                           added_prompt_tokens_range=[min(added_tokens),max(added_tokens)],
                           model_revision=models[key]["revision"])
    receipt = dict(kind="offline_tokenizer_replay", formal_episodes=0,
                   transformers=version("transformers"), controls_rejected_as_review=negative_checks,
                   controls={k:dict(case_id=v[0], events_sha256=v[1]) for k,v in cases.items()},
                   protocol_sha256=sha(OUT/"protocol.json"), models=result)
    save(OUT/"template_replay.json", receipt)
    print(result)


if __name__ == "__main__":
    main()
