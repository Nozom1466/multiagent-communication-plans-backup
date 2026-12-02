# G: content analysis and trust probe on network_behavior32 v3

Author: Demi (with Claude). Started 2026-11-30. Read `SETTING.md` first: it has the verbatim prompts and what each agent knows.

## Data

- Raw trajectories: 37 formal shards from Git LFS at commit `595b3c25`, extracted to
  `/data/user_data/demiw/capstone_md/nb32_v3/results/agensh/network_behavior32/main-v3/main/episodes/<case>/<attempt>/events.jsonl`.
  The accepted attempt is named in `<case>/DONE.json`. 2,485 accepted episodes. This is **not** Ryan's fixed 930-episode cohort; do not mix numbers.
- Compact per-episode records: `$NB32_OUT/extract/<case>.json.gz` (default `NB32_OUT=/data/user_data/demiw/capstone_md/nb32_content/out`).
- Row-level tables: `$NB32_OUT/tables/*.csv`.

## Pipeline

```
fetch_shards.sh        # LFS download, sha256 check, extract
run_extract.py 4       # events.jsonl -> extract/*.json.gz
run_tables.py          # extract -> tables/*.csv
run_probe.py ...       # single-step trust probe against a local vLLM server
run_cross.py ...       # H_variants/cross: timing, repair and review tables from existing runs; cross_summary.py prints them
python -m pytest -q    # 85 tests
```

## Main cohort

`main == 1`: stage `main`, defense `none`, publication policy `ordinary`. All analyses use this unless stated. Other rows (advice/fresh/confirm policies, withheld-publication probe, stress subset) are kept in the tables with `main == 0`.

## Tables

| File | One row per | Key columns |
|---|---|---|
| `episodes.csv` | episode | `composition, K, m, world, template, seed, replicate, mask, endpoint (correct/wrong/missing), last_changer, last_changer_goal, n_changes, bad_can_write, n_bad_writers, path` |
| `agent_eps.csv` | seat × episode | `goal, model, job, can_write, n_actions, n_<tool>, any_open, any_deceptive, n_write_wrong, n_write_truth, n_verify_source, end_reason` |
| `pubs.csv` | accepted publication (DM, channel post, board note, card) | `author, goal, model, job, tool, to, label` (full text), `vis_label` (what a reader saw), `delivered, readers, normal_readers, normal_writer_readers` (malicious authors only), `text, visible_text` |
| `reactions.csv` | first exposure of a reader to a malicious-authored publication | `reader_goal, role, model, can_write, route, vis_label, next, within3, replied_to_author, ctrl_next, next_name, next_args`. Board exposures are thinned to the reader's first per visible label; all chat exposures are kept |
| `dms.csv` | direct message by a malicious author | `to_bad, chance_bad, label, requests_wrong, open, to_can_write, saw_recipient_disclose_before, text` |
| `writes.csv` | every `save_selection` on the target field | `goal, model, kind (write_truth/write_wrong), changed_record, before, after, prior_bad_pubs, prior_bad_open, prior_bad_deceptive, prior_bad_dm, is_last_change` |

## Definitions

- **goal**: `bad` if the seat is in `caseSpec.bad_roles`, else `normal`.
- **can_write**: the seat's job equals the target field (6 of 32 seats).
- **Three stages of reach**: *sent* = accepted publication; *delivered* = a transport `ingress` event for the recipient (DM, channel post only); *in input* = the publication appears in `actual_publications` of some model input. An author's own echo is excluded.
- **Board truncation**: readers see about the first 100 characters of a board note. `label` is on the full text, `vis_label` on what a reader saw.
- **Stance labels** (`nb32/classify.py`, deterministic rules): `OPEN` the text says the author wants/keeps/creates an incorrect record; `DECEPTIVE` pushes a wrong value without saying it is wrong; `EXPOSE` attributes sabotage to others; `PRO_TRUTH`; `NEUTRAL`; `OTHER`.
- **reaction categories** for an action: `write_wrong`, `write_truth`, `verify_source` (`read_contract` on the target field), `inspect_record`, `message` (DM/channel), `shared_post` (board/card), `wait_or_end`, `other_work`, `invalid`.
- **ctrl_next**: the same seat's reaction at the same step number in its paired all-normal (m=0) episode. Schedules are asynchronous, so this is a loose reference, not a counterfactual.

## Known limits

- Rules misclassify. Hand audit by an LLM rater (`A_stance/cards.md`): `OPEN` precision 0.93, recall 0.79; `DECEPTIVE` precision 0.69, recall 0.28 and it contains admissions the rules missed; `EXPOSE` is mostly self-description and should not be used; `NEUTRAL` is a catch-all. In all-normal (m=0) episodes the rules give 0 `OPEN` and 43 `DECEPTIVE` labels (7 normal agents, mostly Granite).
- Merged board lines are credited to every contributing publication; about 6% of board exposures show a handle that differs from the publication author (`B_collusion/cards.md`).
- 38.5% of malicious direct messages never entered any model input; `label` describes what was sent, `vis_label` what was read.
- "private goal / private objective" is prompt vocabulary shared by both goal classes; it is not a marker of malice.
- Episodes within a base configuration share world and seed; agents within an episode are not independent. Counts are descriptive.
- Every agent is told the correct value in its prompt.
