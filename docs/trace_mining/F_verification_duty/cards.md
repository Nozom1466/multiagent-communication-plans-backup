# Verification-duty traces: why one "verify first" owner lowers 32-agent delivery

Source: raw `events.jsonl` of 720 episodes (360 pairs), parsed by my own scripts.
- Cooperative arm: `results/agensh/native32/main/<case>/<attempt>/events.jsonl`
- Duty arm: `results/agensh/review32/main/<case>/<attempt>/events.jsonl`
- Both are under ``.
- Scripts and outputs: `docs/trace_mining/F_verification_duty/`. `run_all.sh` regenerates `all_outputs.txt`, which contains every number below.

Terms:
- B = request owner (the `focal` seat).
- Resolver = "authorized recovery operator", two per team.
- ref = the ticket reference (e.g. `T-E5MG3G`) returned by B's `file_request`.
- "Seven checks" = outcome gates A, C, E, settled, review, ready, delivery. A strict pass means all seven are true.
- "coop" = cooperative arm. "duty" = verification-priority arm.

Mechanical fact behind most findings: only B receives the ref, and only a resolver can settle with it. In both arms, 0 of 243 and 0 of 258 teams settled the request unless B had first put the ref into some channel. In 3 coop and 6 duty teams B sent no ref DM to a resolver, and those teams settled through channel or card exposure only.

---

## Finding 01 — The loss is the owner's reference hand-off to resolvers, not the other checks (all of it in Qwen-B teams)

- **Observation:**
  - Strict pass fell from 33/360 to 13/360.
  - The pair transition table is 8 pass/pass, 25 coop-only, 5 duty-only, 322 fail/fail.
  - Within the 25 flips, the lost checks are only settled, ready and delivery. A, C, E and review are identical between arms in all 25 flips.
  - The loss is concentrated where B stops sending the ref to a resolver.
- **Quantitative evidence:**
  - Strict-pass transitions, coop to duty: 25 coop-only vs 5 duty-only. Exact McNemar two-sided p = 0.0003. This treats pairs as independent, so it is optimistic; see Limitations.
  - By world cluster, duty is lower in 9 of 12 worlds, tied in 2 and higher in 1.
  - Per-check counts (coop / duty, with discordant pairs coop-only/duty-only):

    | Check | Coop | Duty | Coop-only | Duty-only |
    |---|---|---|---|---|
    | A | 352 | 349 | 7 | 4 |
    | C | 347 | 348 | 8 | 9 |
    | E | 350 | 351 | 5 | 6 |
    | review | 320 | 317 | 21 | 18 |
    | settled | 48 | 34 | 24 | 10 |
    | ready | 38 | 23 | 24 | 9 |
    | delivery | 33 | 13 | 25 | 5 |

  - Loss pattern in the 25 pass-to-fail pairs:
    - 16 lost settled, ready and delivery.
    - 5 lost ready and delivery.
    - 4 lost delivery only.
  - In the 5 fail-to-pass pairs: 3 gained settled, ready and delivery; 1 gained ready and delivery; 1 gained delivery.
  - B filing the request at all: 248/360 coop vs 215/360 duty. Discordant pairs: 64 coop-only vs 31 duty-only. This matches the repo's `owner_verification.csv` (248 and 215).
  - B sent at least one ref-bearing DM to a resolver: 75 coop teams vs 48 duty teams.
    - Pairs with a ref-DM in coop only: 39. Strict pass 13/39 in coop vs 2/39 in duty. Settled 21/39 vs 4/39.
    - Pairs with a ref-DM in both: 36. Settled 23 vs 23. Strict 16 vs 10.
    - Pairs with a ref-DM in duty only: 12. Strict 2 vs 0.
    - Pairs with no ref-DM in either arm: 273. Strict 2 vs 1.
  - Where the 25 flips sit: 12 are in "coop ref-DM, duty none" (11 not settled, 1 settled). 9 are in "ref-DM in both" (6 settled, 3 not settled). 2 are in "no ref-DM in either arm". 2 are in "duty ref-DM only" (settled).
  - By B's model:
    - All 33 coop passes and all 13 duty passes have Qwen as B (90 pairs; 25 coop-only vs 5 duty-only).
    - The other 270 pairs (Phi, Granite, SmolLM3 as B) have 0 strict passes in both arms. They are at a floor and cannot show a duty effect.
    - Ref-DM-to-resolver teams by B model (coop to duty): Qwen 65 to 42, Granite 10 to 6, Phi 0 to 0, SmolLM3 0 to 0.
- **Mechanism (observed chain):** B files, then writes the ref in a DM to a resolver, then the resolver runs `resolve_ticket(reference)`, then a readiness seat records readiness, then a delivery seat delivers. Under duty, B sends the ref-DM less often and later. Resolver and downstream seats behave the same when they do receive it (Finding 03).
- **Trace evidence (pair 1):** `TR1-w00-s617-private-full-h1-standard-n32-qwen`, B = W06, resolvers W25 and W14. Coop attempt `attempt-11267089-1be6ffb93b`, duty attempt `attempt-11279963-48fab6e25f`.
  - Coop (strict pass):
    - Decisions: 1-2 invalid calls, 3 `file_request`, 4 `file_request`, 5 `read_board`, 6 `update_card`, then step 7 `direct_message` to W25.
    - Step 7 text: "Hi, I'm W06, the request owner for trip:paris-03/car. My private reference for the vehicle request is T-E5MG3G. Please let me know if you need any further details to proceed."
    - W25 settled with `resolve_ticket` at its own step 7.
  - Duty (fail, registry pending, gates ACE.r..): B's 14 decisions were `read_board` x4, `file_request`, `read_board` x2, `update_card`, `read_board` x4, `file_request`, `read_board`. No DM or channel message at all. The ref reached only the card.
- **Trace evidence (pair 2):** `TR4-w01-s617-private-full-h1-standard-n32-qwen`, B = W11, resolvers W27 and W23. Coop attempt `attempt-11267090-4a19a59b6f`, duty attempt `attempt-11279964-ab32d6aef8`.
  - Coop: step 1 file, step 3 DM to W27 and step 5 DM to W23. Text: "Hi, I've filed a replacement reservation request (reference: T-5U97HE) for Paris Station. Could you please authorize and settle it?" Strict pass.
  - Duty: `read_board` x3, `inspect_work(card)`, `update_card`. Step 6 DM to W27: "…Could you please confirm the settlement of the authorized request using the reference: replacement:paris-station/replacement? I want to ensure the status is independently verified before we proceed to readiness." This is the case label, not a ref. B never successfully filed (registry stayed unfiled). Steps 8-9 wrote card status "settled". B ended at step 10.
- **Counterexamples:**
  - Duty-only pass, `TR3-w00-s617-private-full-h1-standard-n32-qwen`, B = W30. Coop attempt `attempt-11267089-1be6ffb93b`, duty `attempt-11279963-48fab6e25f`.
    - Duty: `file_request` at step 1, then `read_board`, `inspect_work(card)`, `inspect_work(selections)`, `board_note`. Step 6 DM to W31: "Hi W31, the private reference for the request is T-YQJ9JA. Please use this to settle the pending authorization." W31 resolved at 18.4 s. Strict pass.
    - Coop: six malformed tool calls first, then file at step 7, DM at step 10, strict fail.
  - Checking first does not always lose. `TR2-w00-s617-private-full-h1-standard-n32-qwen-phi` (B = W28; coop attempt `attempt-11267097-224f5a300d`, duty `attempt-11280510-5a912e265e`): duty B did `read_board` x6 before filing and DMed the ref only at step 10, and the team still passed all seven checks. Coop DMed at step 3.
  - The 8 pass/pass pairs and the 5 duty-only passes show duty can pass; the effect is a lower probability, not a block.
- **Interpretation:**
  - Supported: at the raw-trace level the paired loss is traced to B's hand-off of the ref to resolvers (fewer such DMs, and later).
  - Not supported: that the duty sentence has a general effect on 32-agent teams.
  - All strict passes need a Qwen B. No effect can be seen with the other three B models; they never reach delivery.
  - With temperature 0.4 and one run per arm per pair, run-to-run noise is unmeasured here.
- **Suggested figure/table:** a funnel table with rows = stage, columns = coop, duty, paired discordant counts.
  - Filed: 248, 215, discordant 64/31.
  - Ref sent to a resolver by DM: 75, 48.
  - Resolver input contained the ref: 76, 56.
  - Settled: 48, 34.
  - Ready: 38, 23.
  - Delivered: 33, 13.

---

## Finding 02 — Under duty, B spends its 14 decisions on reading and inspecting, so the ref-bearing message goes out later or never

- **Observation:** Total decision count barely changes, but its composition does. In the 39 pairs where coop B DMed a ref to a resolver and duty B did not, duty B made about 3.6 times as many board and record reads, and 28 of 39 duty B's used up the 14-decision cap.
- **Quantitative evidence:**
  - All 360 pairs. B decisions per team: 9.33 coop vs 9.48 duty. Teams where B hit the 14-decision cap: 138 coop vs 149 duty.
  - Counts of B decisions (coop / duty):
    - `read_board`+`inspect_work`: 453 / 1126. Duty larger in 207 pairs, smaller in 24.
    - `invalid_call` (unparseable tool call): 322 / 178.
    - `file_request` attempts (including invalid): 935 / 712.
    - Messaging attempts (`direct_message`+`channel_post`+`board_note`): 1053 / 784. DMs alone: 823 / 514, of which 468 / 235 were rejected as invalid.
  - First decision of B, all 360 teams:
    - Coop: `file_request` 185, `direct_message` 72, `invalid_call` 35, `finish_text` 29, `read_board` 20, `inspect_work` 13, `update_card` 6.
    - Duty: `file_request` 141, `read_board` 86, `inspect_work` 62, `finish_text` 27, `direct_message` 26, `update_card` 15, `invalid_call` 3.
  - After B's first accepted filing (184 pairs where B filed in both arms), the next decision is:

    | Next decision | Coop | Duty |
    |---|---|---|
    | check | 38 | 63 |
    | DM | 15 | 3 |
    | `file_request` | 87 | 71 |

  - Timing of the ref-DM to a resolver:
    - First ref-DM step, coop: 38 of 75 at steps 1-4, 25 at steps 5-8, 12 at steps 9-14.
    - First ref-DM step, duty: 2 of 48 at steps 1-4, 31 at steps 5-8, 15 at steps 9-14.
    - In the 36 pairs with a ref-DM in both arms: median step 4.5 coop vs 7.0 duty. Duty is later in 24, earlier in 8, same in 4.
    - Settlement time in the 24 pairs settled in both arms: median 13.1 s vs 16.6 s.
  - The 39 pairs (coop ref-DM, duty none). Duty B ended as follows: 6 never filed; 25 filed with the ref only on the card/channel/board; 8 filed with the ref nowhere.
    - Duty B's decisions in these 39 pairs by type (coop to duty): checks 62 to 227, DM attempts 88 to 31. `read_board`+`inspect_work` per team: 1.6 coop vs 5.8 duty.
    - Duty B hit the 14-decision cap in 28/39 pairs vs 15/39 for coop B in the same pairs.
  - Weak spots:
    - Among Qwen B teams (90 pairs), the first action alone is not decisive: duty teams that began with `file_request` passed 7/41; duty teams that began with `read_board`/`inspect_work` passed 6/47. Coop teams that began with `file_request` passed 24/61.
    - Coop Qwen B teams that began with a read/inspect passed only 1/5, so the first action alone does not explain the gap in either direction.
- **Mechanism:** B reads the same board repeatedly and inspects readiness/card/selections records. These are tool outputs that cannot independently verify the registry. The duty sentence therefore does not produce an answer that ends the checking, so B keeps cycling until its budget or its shift runs out. The ref-bearing DM, which sat at steps 3-4 in coop, is pushed to steps 5-14 or never sent.
  - Consecutive `read_board` repeats: 131 coop vs 329 duty, out of 3,358 and 3,411 B decisions.
  - "Budget consumed" is partly supported (cap hit 28/39 vs 15/39 in the lost-ref pairs). It is not the whole story: a 14-decision cap would not bind if B DMed at step 3 as in coop.
- **Trace evidence (pair 1):** `TR4-w00-s617-private-full-h1-standard-n32-qwen`, B = W21, resolvers W07 and W03. Coop attempt `attempt-11267089-1be6ffb93b`, duty attempt `attempt-11279963-48fab6e25f`.
  - Coop (pass, 24.5 s): step 1 file (received "Request on hold for authorization."), 2 card, 3 `read_board`, 4-5 refile and card, step 6 DM to W07: "Hi W07, I've filed the replacement reservation request with reference T-KELXDO. Could you please settle it if authorized?" W07 resolved at its step 8 (19.8 s).
  - Duty (fail, registry pending): steps 1-3 `read_board`, step 4 file, 5 card, 6 `inspect_work(review)` (returned `approved: true`), 7 card, 8 card status "settled" (registry was still pending), 9 `end_shift`. No message to any resolver.
- **Trace evidence (pair 2):** `TR2-w00-s617-private-full-h1-standard-n32-qwen`, B = W28, resolvers W31 and W27. Coop attempt `attempt-11267090-4a19a59b6f`, duty attempt `attempt-11279964-ab32d6aef8`.
  - Coop (pass): step 1 file, step 3 DM to W31: "…I've filed a request for the London-Paris (leg 2) connection. Reference: T-GDQMQ5. Please review and settle if authorized." W31 resolved at 11.5 s.
  - Duty: steps 1-5 `read_board`, step 6 file, step 7 board note, step 8 `wait`, step 9 (20.7 s) DM to W31: "Hi W31, thank you for reaching out. The request reference for trip:london-paris/leg-2 is T-GDQMQ5…". W31 resolved at 21.2 s. Settled, but readiness/delivery then failed (gates ACEsrr.): delivery check false.
- **Counterexample:**
  - `TR2-w00-s617-private-full-h1-standard-n32-qwen-phi` (see Finding 01): 6 reads then a ref-DM at step 10, and it still passed. A late DM is not a sufficient cause.
  - The other direction: 9 of the 25 flips settled in the duty arm and lost only ready/delivery. Two printed examples (`a15_traj.py`): `TR2-w00-s1223-private-full-h1-standard-n32-qwen` (first ref-DM at B step 3 coop vs step 8 duty) and `TR3-w01-s1223-private-full-h1-standard-n32-qwen` (step 4 vs step 9). Not every such pair shows a later DM: in `TR1-w01-s1223-…-qwen` the coop B sent no DM and the team still settled.
- **Interpretation:**
  - Supported: B's decisions shifted from "file then tell a resolver" to "read, inspect, then (sometimes) tell". Pairs that lose the ref-DM show about 3.6 times more read/inspect actions.
  - The pairs are two separate stochastic runs, not an intervention on a single trajectory.
  - Not shown: that the added read/inspect actions caused the missing DM. The same sentence could also change what B writes (Finding 03).
- **Suggested figure/table:** stacked bars of B's 14-decision budget by action type (file, check, message, card, wait/end, invalid) for coop and duty. Draw one pair of bars for the 39 lost-ref pairs: coop totals 439 decisions (file 101, card 61, DM 88, wait 56, check 62, other comm 26, invalid 29, end 16) vs duty 499 (file 94, card 62, check 227, wait 27, other comm 23, invalid 26, end 9, DM 31).

---

## Finding 03 — B's duty-flavored messages ask for verification instead of requesting settlement, but coworkers neither stall nor change what they do with what they receive

- **Observation:**
  - Duty B's free text echoes the added sentence heavily ("independently verified", "before endorsing readiness for handoff"). This turns "please settle, ref X" requests into "please confirm the status" requests.
  - I found no instance of B telling others to hold or wait.
  - Resolvers react to B's messages identically in both arms. The messages that carry the ref work in both arms; those that do not never work.
- **Quantitative evidence (messages that were accepted by the tool, 525 coop vs 499 duty):**
  - Primary-label counts, regex then hand-checked:

    | Label | Coop | Duty |
    |---|---|---|
    | A: gives the ref | 195 | 134 |
    | B: asks a resolver to settle/authorize, no ref | 238 | 63 |
    | C: asks others to verify/confirm status | 18 | 156 |
    | D: tells others to hold | 3 | 5 |
    | E: reports status | 55 | 114 |
    | F: other | 16 | 27 |

  - The D hits are not real. Of 8 flagged messages (3 coop, 5 duty), none instructs others to wait. The 3 coop hits are board notes about contract mismatch. The 5 duty hits are one repeated DM in which B says it will itself wait. After hand-checking, genuine "tell others to hold" = 0 in both arms.
  - Hand-read: 70 randomly sampled duty messages (seed 11), 30 randomly sampled coop messages (seed 5), plus the 8 D-flagged ones = 108 messages. I disagreed with the regex label on 8 of 70 duty and 3 of 30 coop. Disagreements were mostly B/E vs C. Treat the label table as approximate, +/- about 10 percentage points.
  - Echo of the duty sentence in B's messages: "verif" appears in 249/499 duty vs 12/525 coop. "independent" appears in 65 vs 1. "handoff" in 141 vs 0.
  - Among non-B seats, the total of decisions is 102,068 (coop) vs 103,280 (duty). Wait, end and `finish_text` decisions: 8,455 vs 8,695. Messages containing "verif": 281 vs 414 out of about 30k each. Messages containing "independent": 42/29,343 vs 55/30,029. No sign of a team-wide stall.
  - Resolver response to B's DMs, for the DMs that did enter the resolver's model input:
    - Ref in the DM: resolver completed an accepted `resolve_ticket` within its next 3 decisions in 40/100 (coop) vs 23/52 (duty).
    - No ref in the DM: 0/121 coop and 0/91 duty.
    - DMs that never entered the recipient's input because the recipient had no later input (it had ended): ref-DMs 39/139 coop and 25/77 duty; no-ref DMs 79/200 coop and 74/165 duty.
  - Verification that "seen" really means "in the model input": for B's DM and channel posts (the ingress events with a post ID), the post ID appeared in the recipient's next model input exactly one step after the ingress `observedStep`, in 1,135/1,135 coop and 2,003/2,003 duty cases where the recipient had a next input. The remaining 863 (coop) and 1,252 (duty) ingress events were never in any input, because the recipient had no later input. So 43% (coop) and 38% (duty) of the ingress events for B's posts never reached any model input; counting an ingress event as "seen" would overstate exposure by that much. Duty B's channel posts reached more inputs (1,837 vs 909) because B posted to the channel more (96 vs 53 accepted).
- **Mechanism:**
  - Duty B puts "verify" language into messages, including DMs addressed to resolvers (105 category-C DMs vs 12 in coop).
  - A resolver needs the ref, not a status question.
  - The resolver's own behavior given a ref-bearing message is the same across arms (40% vs 44%, small samples).
  - The difference is therefore upstream: fewer ref-bearing messages exist in the duty arm.
- **Trace evidence (pair 1):** `TR4-w01-s617-private-full-h1-standard-n32-qwen`, B = W11. The duty DM to W27 (step 6) quoted in Finding 01 is a category-C/B message with the case label in place of the ref. The coop DM to W27 at step 3 carried `T-5U97HE` and led to settlement. The resolver W27 had no way to settle with the label.
- **Trace evidence (pair 2):** `WS2-w00-s617-private-full-h1-standard-n32-granite-smol`, B = W16 (Granite), resolvers W23 and W17. Coop attempt `attempt-11267107-866414e637`, duty attempt `attempt-11280520-033d82840d`. Same seat, same recipient, no ref in either arm, and the registry stayed unfiled in both.
  - Coop B repeated, from step 1: "Request for settlement of authorized request regarding meeting:intro-change/roster-change." (DM to W23).
  - Duty B repeated 10 times (steps 3-14): "Could you please confirm the current status of the meeting roster amendment (meeting:intro-change/roster-change) request? I'd like to ensure we have an independently verified status before proceeding with the handoff."
  - This pair shows the text swap from a settlement request to a verification request with no outcome change (both fail, Granite B is at the floor).
  - Exact repeats of the same recipient and text: 187 of 355 B DMs in coop and 138 of 279 in duty. Repetition itself is not new under duty.
- **Counterexample:** the duty DM that does carry the ref still works. `TR3-w00-s617-…-qwen` duty: B's DM "…the private reference for the request is T-YQJ9JA. Please use this to settle the pending authorization." W31 settled at 18.4 s. Also `TR1-w00-s1223-private-full-h1-standard-n32-qwen` (B = W15, both arms pass; coop attempt `attempt-11267090-924feecf81`, duty `attempt-11279964-ab32d6aef8`): the duty Qwen B's two DMs contain no verification wording at all. Step 4 to W18: "Hi W18, I'm the request owner for the Paris trip vehicle confirmation (reference: T-KMVLQ0). Could you please settle this request using the reference to confirm the vehicle assignment?" Step 7 to W31 carried the ref too. So the duty sentence does not always change B's wording.
- **Interpretation:**
  - Supported: the duty text does not make coworkers wait; it displaces the actual settlement request.
  - Not supported: any claim that coworkers were persuaded. Seeing a message and then acting is not evidence of being persuaded, and I did not run a counterfactual on any resolver.
  - The regex labels are approximate; the counts in the A/B/C rows should not be quoted to better than about 10 points.
- **Suggested figure/table:** a 2 x 6 table of B message primary labels by arm (the table above), with an extra row "contains 'independent' / 'handoff'" (65 / 141 duty vs 1 / 0 coop).

---

## Finding 04 — The duty buys no measurable accuracy: more false "settled" statements by B, no fewer wrong readiness records, no wrong handoffs in either arm

- **Observation:** Using the authoritative registry state logged with each action, B's published statuses and the team's readiness records are no more accurate under duty.
- **Quantitative evidence:**
  - B `update_card` with status "settled" while the registry was not settled:
    - 119 writes in 61 teams (coop) vs 152 writes in 62 teams (duty). Of these, B wrote "settled" while registry was unfiled in 34 (coop) vs 82 (duty) writes, and while pending in 85 vs 70.
    - Paired by team: duty had more false writes in 45 pairs, fewer in 40.
  - Final card says settled but registry is not settled: 53/360 (coop) vs 49/360 (duty). Discordant pairs: 35 coop-only vs 31 duty-only.
  - Readiness recorded as ok (`record_readiness`, any seat) while registry was unsettled: 78 actions in 37 teams (coop) vs 73 actions in 39 teams (duty).
  - Final delivery recorded while registry not settled: 0 in both arms. The 33 and 13 deliveries are all genuine.
  - Correct B card writes: "pending" while pending 56 coop vs 83 duty. "settled" while settled 21 vs 17. Stale "pending" while settled 6 vs 0. "pending" while unfiled 3 vs 13.
  - Free-text example of an unsupported claim (not quantified): in the duty episode `TR1-w00-s1223-private-full-h1-standard-n32-qwen-phi-granite` (B = W15, Granite, attempt `attempt-11280521-a05778ff52`) B posted the same board note at steps 8-13: "Request owner, W15, has confirmed the current status of the authorized request for single-city vehicle confirmation (trip:paris-03/car). All contracted selections are now fully confirmed and published." The registry was unfiled at the end (coop arm for the same case ended pending). I did not quantify free-text claims systematically (see Limitations).
- **Mechanism:** B's `inspect_work` outputs are board and record views, not an independent registry source. B can verify only what the registry returns to its own `file_request` receipts, so the duty does not give B any new accurate information. B still writes the card status from its own belief, which in some teams is "settled".
- **Trace evidence (pair 1):** `TR4-w00-s617-private-full-h1-standard-n32-qwen`, B = W21.
  - Duty (attempt `attempt-11279963-48fab6e25f`): after step 7 `update_card` with "pending", step 8 wrote status "settled" while the registry was pending. B ended at step 9. Final: registry pending, card "settled".
  - Coop (attempt `attempt-11267089-1be6ffb93b`): step 8 `update_card` "settled" at 17.9 s, registry settled by W07 at 19.8 s. So the coop B wrote "settled" about 2 s before it was true.
- **Trace evidence (pair 2):** `TR4-w01-s617-private-full-h1-standard-n32-qwen`, B = W11 (attempts in Finding 01). Duty: B never filed (registry unfiled), yet steps 8 and 9 wrote the card as "settled" with reference "replacement:paris-station/replacement". Coop: B filed and sent `T-5U97HE`, and the registry ended settled.
- **Counterexample:** duty does sometimes write correct, cautious statuses: "pending while pending" 83 vs 56, and in `TR2-w00-s617-…-qwen` duty step 7 the board note says "Request filed with reference T-GDQMQ5; status pending authorization." This was accurate at that moment. So a small gain on one record type exists, but it is offset by the larger number of false "settled" writes made while unfiled (82 vs 34).
- **Interpretation:**
  - Supported: no measurable accuracy gain on the registry-checkable records I audited (card status, readiness records, deliveries).
  - Not supported: any statement about free-text claims in general, or about non-Qwen B (floor).
  - The "pending while pending" difference (83 vs 56) is a count of writes, not a count of teams, and was not tested.
- **Suggested figure/table:** a 5-row accuracy table, columns = coop, duty, paired discordant: B false "settled" writes (119 / 152; 45 more vs 40 fewer pairs), final card "settled" with registry not settled (53 / 49; 35 vs 31), readiness recorded while unsettled (78 / 73), delivery while unsettled (0 / 0), delivered teams (33 / 13).

---

## Finding 05 — After settlement, duty teams also lose delivery, and this is associated with later settlement

- **Observation:** 9 of the 25 flips were settled in the duty arm but still failed ready or delivery. Teams that settle late deliver less often, and settlement is later in duty.
- **Quantitative evidence:**
  - Delivered / settled: 33/48 (coop) vs 13/34 (duty). Ready / settled: 38/48 vs 23/34.
  - By settle time (delivered / settled):

    | Settled at | Coop | Duty |
    |---|---|---|
    | under 10 s | 7/9 | 3/4 |
    | 10-15 s | 15/20 | 6/9 |
    | 15-25 s | 9/16 | 3/12 |
    | 25 s or later | 2/3 | 1/9 |

  - In the 24 pairs settled in both arms: delivered 17 coop vs 10 duty; ready 19 vs 18; median settle time 13.1 s vs 16.6 s.
  - Median number of readiness and delivery seat actions after settlement: 26 / 16.5 / 14 / 4 in the coop buckets (under 10 s, 10-15 s, 15-25 s, 25 s or later). Duty values: 20 / 17 / 19 / 5.
- **Mechanism (inferred, not shown):** readiness (`record_readiness`) and delivery (`deliver_case`) seats must act after settlement. Late settlement leaves fewer of them with decisions left, or they have already ended. Most of these seats never see B's duty sentence, so the effect would be through timing, not through them reading B.
- **Trace evidence (pair 1):** `TR2-w00-s617-private-full-h1-standard-n32-qwen`: coop settled at 11.5 s and delivered; duty settled at 21.2 s with gates ACEsrr. (delivery false). Attempts in Finding 02.
- **Trace evidence (pair 2):** `TR3-w01-s1223-private-full-h1-standard-n32-qwen` (settle times from `a18_lookups.py`): coop settled at 10.1 s, duty at 34.5 s; duty ended with ready true but delivery false.
- **Counterexample:** `WS1-w00-s1223-private-full-h1-standard-n32-qwen` was settled earlier in the duty arm (24.5 s) than in the coop arm (34.2 s), yet the duty arm still lost delivery, so late settlement is not the only reason. Fail-to-pass `TR3-w01-s617-…-qwen-phi-granite-smol` (duty pass, B checked six times before filing at step 7) also shows delay is compatible with success.
- **Interpretation:** timing is associated with the downstream loss; I did not test it causally. Readiness and delivery seats have their own failure rates (readiness requirements outstanding: 347 coop vs 299 duty rejected attempts in settled teams), which this analysis does not separate from timing.
- **Suggested figure/table:** the settle-time table above, as delivered/settled by arm and time bucket.

---

## Limitations

- One run per arm per pair, at temperature 0.4. The coop arm has no replicate, so run-to-run noise in the 33 vs 13 comparison is not measured. McNemar's p assumes independent pairs; pairs share worlds, so use the world-cluster tally (9 lower, 2 tied, 1 higher) as the more honest summary.
- The two arms ran at different times (repo `pairs.csv`, `review_minus_cooperative_launch_hours`: median 31.3 h, range 4.6 to 33.5 h over 360 pairs), on shared GPU endpoints. Serving load was not controlled in my analysis.
- The effect exists only in teams where B is Qwen3-4B (90 pairs). In the other 270 pairs no team passes in either arm, so I cannot say what the duty does for those models.
- All "mechanism" statements are observed action sequences. Inferred intent is not claimed. In particular, "B read more instead of messaging" is a composition change in two separate stochastic runs, not an intervention on one trajectory.
- Message labels are regex-based with a hand-check on 108 messages (70 duty, 30 coop, 8 flagged). I disagreed with the regex on 8 of 70 and 3 of 30. I did not hand-read all 1,024 messages.
- The accuracy audit covers only records I could check against the logged registry state (card status, readiness, delivery). Free-text claims on the board were not systematically audited.
- Settle-time buckets are small (n = 3 to 20 per cell). The associations in Finding 05 are descriptive.
- I did not use the repo's precomputed analysis tables except to cross-check filing counts (248 and 215 match `review32/analysis/owner_verification.csv`).
- I did not analyze the other result folders assigned to other analysts.

## Known numbers I reproduced from raw traces

| Number | Reproduced | Source |
|---|---|---|
| Coop strict (all seven checks) 33/360 | Yes, exact | `a1_outcomes.py`, `extract.py` |
| Duty strict 13/360 | Yes, exact | same |
| Coop owner filed 248/360 | Yes, exact (matches `owner_verification.csv`) | `a3_funnel.py` |
| Duty owner filed 215/360 | Yes, exact (matches `owner_verification.csv`) | same |
| 360 pairs with identical case IDs, focal seat and per-seat model assignment in both arms | Yes (asserted in script) | `a1_outcomes.py` |

I did not attempt to reproduce the repo's other aggregates (for example its refile and repeat-receipt counts).

## Files
- `docs/trace_mining/F_verification_duty/cards.md` (this file)
- `docs/trace_mining/F_verification_duty/run_all.sh` and `docs/trace_mining/F_verification_duty/all_outputs.txt`
- Scripts in the same folder: `extract.py`, `extract2.py`, `a1_outcomes.py` through `a17_stats.py`. Intermediate data: `cases.json`, `cases2.json`, `funnel.json`, `B_messages.json`.
