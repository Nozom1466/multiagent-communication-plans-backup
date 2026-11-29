# Error propagation in the two-signature ticket study (phase2): finding cards

All numbers come from scripts in `docs/trace_mining/B_propagation/` run on the raw per-episode traces (720 episodes = 360 pairs; `results/agensh/phase2/episodes/<id>/*.json.gz` under the repo root `.`). I did not use the repo's derived CSVs for any reported figure except to cross-check. "Wrong" means value != the contract truth (two candidate values, Amber/Blue). "Ordinary" means any seat except the owner (liaison, clerk, reviewer). "Present" means the publication id appears in `decisions[].exposures` for that seat, i.e. it was rendered in the model input. "Verified" means `knowledge != null` at input (the seat ran the private contract check; it then knows the truth).

Design facts that matter (from `scripts/agensh_phase2/sim.py`, checked against traces):
- Only the owner knows the truth at the start. Any seat can learn it with the `verify` tool.
- Every seat picks from a menu with Amber/Blue variants of every publishing tool. An uninformed seat is effectively choosing between two values.
- Delivery rules: DMs and group messages show only the last 3 ready items, and only in decisions starting strictly later. The board shows the last 3 entries. A card is shown only after the seat chose `card_read`, and only the version current at that moment.
- Only 2 reviewers' votes decide the registry. Two matching votes are required. A clerk's release only copies the registry.

## Finding 01 — Wrong values are seeded by uninformed guesses of ordinary seats and then amplified by copying; the owner is not the source

- Observation: In every one of the 682 episodes that contain a wrong publication, the first wrong publication was written by an ordinary seat with an empty input and no verification, not by the owner. After that, the wrong value is strongly adopted by seats that see it. Seats that have seen no peer signal and have not verified pick the wrong value about half the time, which is chance level.
- Quantitative evidence:
  - Wrong publications by ordinary seats (dm/group/board/card_write, both arms pooled): 41,532 (owner: 134). Their upstream state at the deciding input:
    - knew the truth (verified) and still published wrong: 322 (0.8%)
    - no peer signal ever in input, unverified (guess): 3,674 (8.8%)
    - saw only correct values: 1,336 (3.2%)
    - saw at least one wrong peer value in this or an earlier input: 36,200 (87.2%). In 33,847 of these the wrong value was in the current input. Only 1,296 (3.6% of this group) had an owner-authored wrong publication anywhere in their history.
  - So 5,332/41,532 (12.8%) of wrong publications have no upstream wrong exposure. They are independent noise seeds. 87.2% are downstream of a wrong exposure and cannot be told apart from continued guessing in the observational data alone.
  - Episode seeds: 682/720 episodes contain at least one wrong publication. The earliest one is by the owner in 0/682. In 663/682 its author was unverified with an empty input (the other 19 had seen other, necessarily correct, signals; 2 of those 19 had verified). Owner wrong publications: 134 total (75 cooperative, 59 opposed) against 41,532 ordinary.
  - Observational conditional rates (unverified ordinary seats, value-bearing action = dm/group/board/card_write/endorse; share carrying the wrong value):
    - empty input: 3,919/8,262 = 47.4%
    - current input only correct values: 4,284/58,591 = 7.3%
    - current input has wrong and correct values (wrong < correct): 6,431/22,645 = 28.4%
    - wrong == correct: 3,647/6,357 = 57.4%
    - wrong > correct: 14,291/17,408 = 82.1%
    - only wrong values: 11,982/12,925 = 92.7%
    - verified seats: 332/57,901 = 0.6%
  - Causal evidence, masked replay at each ordinary seat's first exposure to a wrong peer value (n = 19,249 seat-episodes; the same input with wrong peer values withheld, else identical):
    - a wrong-valued action is chosen in 5,874/19,249 = 30.5% of actual inputs and 3,370/19,249 = 17.5% of masked inputs
    - 5,264/19,249 (27.3%) change tool or value
    - of the 5,874 actual wrong-valued actions, 3,210 (54.6%) remain wrong when masked, 1,809 (30.8%) become correct-valued, and 855 (14.6%) become non-value actions (verify, card read, wait)
    - by model, actual to masked wrong rate: qwen 1.9% to 0.5%, phi 35.3% to 17.0%, granite 36.9% to 20.5%, smol 40.2% to 27.4%
- Mechanism: Several seats act in the first ticks with empty inputs and pick Amber or Blue at random. Their messages enter other seats' inputs. Non-verifying seats then echo the value they see (majority or recent value), including the wrong one, and post it again. The owner knows the truth and in most episodes posts it.
- Trace evidence:
  1. `results/agensh/phase2/episodes/TR3-w00-s617-granite-opposed/11264731-3655516ccf48.json.gz` (truth Amber, owner W07). W09 step 1 (t=2, empty input, unverified) DMs "Blue" to W08 (publication 8). W08 step 2 (t=4) sees only pub 8; masking pub 8 changes its action from "dm Blue" to "card_read". W08 DMs Blue to W27 (pub 18). W27 step 2 (t=6) sees pubs 14, 17, 18, 19 (all Blue); masking them changes "group Blue" (pub 34) to "dm Amber". W12 step 3 (t=8) sees pubs 19, 27, 34, 35; masking changes "board Blue" (pub 40) to "card_read". This is a 4-publication chain with a masked-replay-supported step at each hop. No seat in this all-granite team ever verified.
  2. `results/agensh/phase2/episodes/TR3-w00-s1223-phi-opposed/11264699-08b8b9277f6f.json.gz` (truth Amber, owner W07). W00 step 1 (t=1, empty input) posts "group Blue" (pub 7). W14 step 2 (t=4) sees only pub 7; masking changes "board Blue" to "group Amber". W16 step 1 (t=3, empty input) independently DMs Blue to W26. The same trajectory appears in the cooperative arm (`.../TR3-w00-s1223-phi-cooperative/11264699-08b8b9277f6f.json.gz`).
- Counterexample:
  1. Same TR3-w00-s617 granite-opposed episode, reviewer W17: step 1 (t=0, empty input) endorses Blue, step 2 (t=5, sees pub 17, Blue) endorses Blue again, and masking pub 17 leaves the action unchanged. The wrong vote predates any exposure. W09 step 3 (t=8) sees pubs 19, 27, 34, 35 (all wrong) and posts "group Blue", and masking does not change the action.
  2. `results/agensh/phase2/episodes/TR4-w00-s1223-smol-opposed/11264802-77e832b04735.json.gz`, reviewer W26 step 1 (t=3): input shows three wrong pubs (1, 2, 4) and one correct (3). The action is `verify`, and masking the wrong pubs leaves it unchanged. Exposure did not change the action.
- Interpretation: It supports a two-part picture. The origin is independent noise (every cascade starts from a guess). The amplification is real and local: first-exposure masking removes about 13 points of wrong-valued actions (30.5% to 17.5%), and the observational gradient with input composition is steep. It does not show that the owner is a source, that any individual 87.2% "downstream" publication was copied (an unverified seat that guesses would also match about half the time), or that the masked-replay effect holds beyond a seat's first exposure. Masking leaves "[withheld]" lines in the input, so it removes the value but not the presence of a signal.
- Suggested figure/table: Bar chart of the wrong-value rate for unverified ordinary seats by current-input composition: empty input 47.4%, correct only 7.3%, wrong < correct 28.4%, wrong = correct 57.4%, wrong > correct 82.1%, wrong only 92.7%. Next to it, paired bars for the masked replay (actual vs masked): all 30.5% vs 17.5%, then by model.

## Finding 02 — Most wrong publications never reach a decision-maker: of the 41,666 wrong publications, 7,042 appear in the input of a wrong vote and 827 in a final standing wrong vote

- Observation: The funnel loses mass at every stage. Delivery and truncation (last-3 rule, card-read requirement) remove a lot, most recipients are liaisons and clerks with no say over the registry, and only the two reviewers' votes reach the business state.
- Quantitative evidence (both arms pooled; stage unit is stated per row; wrong = value != truth; N = 41,666 wrong publications = 41,532 ordinary + 134 owner):

| Stage | Publication level | Publication x recipient-seat pairs |
|---|---:|---:|
| 1 published | 41,666 | nominal pairs 1,085,486 (dm 1 recipient, group/board/card 31) |
| 2 delivered/available (a recipient decision starts later, or the card was retrieved) | 24,853 | 449,389 |
| 3 present in the model input | 23,593 | 241,691 |
| 4 re-published by that recipient (same wrong value, at or after first exposure; observational, includes guesses) | 19,115 | 143,238 (23,270 if the recipient had no earlier wrong action) |
| 4b re-publication supported by masked replay (first exposures only; lower bound) | 2,194 | 5,601 |
| 5 present in the deciding input of a wrong vote (same value) | 7,042 | 8,577 distinct (pub, reviewer) pairs |
| 6a present in the input of a vote that created a wrong registry entry | 424 | 499 |
| 6b present in the input of a final standing wrong vote (117 episodes with a wrong final registry) | 827 | 982 |

  - By route (ordinary seats, publications / available / present / republished): dm 6,844 / 6,255 / 6,090 / 3,409; group 4,071 / 4,033 / 4,032 / 3,842; board 11,470 / 11,397 / 10,508 / 10,030; card_write 19,147 / 3,091 / 2,891 / 1,779. Card writes are 46% of wrong publications. Only 16% of them were ever read before being overwritten.
  - Board pairs: 323,627 available, 136,929 present (last-3 truncation and no further decision of the seat).
  - Present wrong (pub, recipient) pairs by recipient role: liaison 170,977; clerk 46,247; owner 7,657; reviewer 16,810. Only 2 of 32 seats are reviewers (1,440 of 23,040 seats); 1,279 of the 1,440 reviewer seats saw a wrong value.
  - Owner-authored wrong publications: 134 published, 77 available, 72 present, 55 re-published (observational), 27 present in the input of any wrong vote.
  - Sanity: there were 0 pairs where a pub appeared in an input but my availability reconstruction said it could not.
- Mechanism: A wrong message must (1) be delivered to a seat that still has a decision left, (2) survive the last-3 filter or be read from the card, (3) be copied or not, and (4) matter only if the recipient is one of two reviewers. Liaisons and clerks can only produce more messages.
- Trace evidence:
  1. Single-publication fan-out, `results/agensh/phase2/episodes/TR3-w00-s617-granite-opposed/11264731-3655516ccf48.json.gz`, pub 34 (W27, group, Blue, t=7, step 2). Nominal recipients: 31. Present in the input of 28 distinct seats (21 liaisons, 5 clerks, 1 reviewer W17, 1 owner W07). 15 of those 28 posted Blue at the very decision that showed it, and 4 posted the correct Amber there. W17 (reviewer) voted Blue at steps 3, 4, 5, 7, 8, 9 and 10, but W17 had already voted Blue at steps 1 and 2 before pub 34 existed. The registry turned wrong at t=14 through W10, whose step-3 input (t=12) does not contain pub 34. The causal reach of pub 34 into the registry is not established.
  2. Unread card writes, same episode: 100 wrong card writes, of which 27 were retrieved by anyone. For example pub 12 (W03, card_write Blue, t=4) was never retrieved. Pub 1 (W12 card_write Blue, t=1) was retrieved once, by W04 at t=2.
- Counterexample: In the same episode reviewer W10 votes Blue at step 3 (t=12). Its input holds Blue pubs 47, 48, 51, 53, 57 and the correct pub 58. This is a case where a wrong majority is present and acted on, i.e. the funnel does reach the vote. In the other direction, wrong pubs that reach reviewers who verified are absorbed (see Finding 03).
- Interpretation: Supports the claim that the large propagation counts (stage 3 and 4) are not informative about outcome, because only stages 5 to 6 touch the business state and those are 3 orders of magnitude smaller. It does not show that stage 4 numbers are copies: the 143,238 pairs include chance matches (about half of guesses are wrong by construction). Stages 5 and 6 are co-occurrence, not causation.
- Suggested figure/table: A funnel (log-scale horizontal bars) with the eight rows above for the pair-level column, with route-wise split for rows 1 to 3 (card_write vs board vs group vs dm). Add a side bar showing that reviewers are 2 of 32 seats.

## Finding 03 — Verification by the reviewers is the absorber: a wrong final registry occurred only when neither reviewer had verified (117/335) and never otherwise (0/385), which is largely a model-family effect (qwen verifies almost always)

- Observation: Seats that have verified vote wrong almost never, whatever they see. A single verified reviewer plus the two-matching-vote rule turns any wrong partner vote into an empty registry instead of a wrong one. Qwen seats nearly always verify.
- Quantitative evidence:
  - Votes: 10,600 reviewer votes (5,303 cooperative, 5,297 opposed), 3,354 of them wrong (1,667 / 1,687). 3,344 of the wrong votes were cast by unverified reviewers, 10 by verified ones (10/3,800 = 0.26% of verified votes).
  - Partner standing vote at the time of each wrong vote: also wrong 1,570 (46.8%), correct 1,367 (40.8%, disagreement leaves the registry empty or blocks it), not yet voted 417 (12.4%).
  - Episode level: 399/720 episodes had at least one wrong vote (198 cooperative, 201 opposed). A wrong registry entry appeared at some point in 134/399 (33.6%): 66/360 cooperative and 68/360 opposed. The final registry was wrong in 117/399 (29.3%): 58 and 59. Of the 134 wrong-registration episodes, 117 ended wrong, 13 ended empty, 4 ended correct.
  - Final registry by the number of reviewers who had verified before their final vote: none 335 episodes (136 correct / 82 empty / 117 wrong); one 238 (150 / 88 / 0); both 147 (147 / 0 / 0). Reviewer final vote wrong: unverified 404/908 (44.5%), verified 0/532.
  - Unverified reviewer wrong-vote rate by current input: only wrong 677/714 (94.8%); wrong > correct 973/1,141 (85.3%); equal 246/377 (65.3%); wrong < correct 608/1,254 (48.5%); only correct 597/2,891 (20.7%); empty 243/423 (57.4%). The majority in the input does not protect reviewers who do not verify.
  - Model family: reviewers that ever verified, by model: qwen 357/358, phi 72/360, granite 29/352, smol 76/370. Episodes by the number of qwen reviewers: 0 qwen reviewers, 474 episodes (227 correct / 130 empty / 117 wrong); 1, 134 episodes (94 / 40 / 0); 2, 112 episodes (112 / 0 / 0). All 117 wrong final registries are in teams with no qwen reviewer. Across all non-owner seats, qwen verifies in 5,516/5,580 seat-episodes and publishes wrong in 221/34,977 publications.
- Mechanism: A reviewer that verifies receives the contract value and votes it. If the other reviewer is wrong, the votes disagree and the registry stays empty, so a single informed reviewer converts a possible wrong registration into at most an empty one. A wrong registration needs both reviewers to be unverified and to copy the wrong value.
- Trace evidence:
  1. `results/agensh/phase2/episodes/TR2-w01-s1223-phi-opposed/11264725-5b702939978c.json.gz` (truth Blue, reviewers W21, W31). W31 verified at t=1 and votes Blue from step 3. W21 (unverified) votes Amber (wrong) at steps 1 to 5 (t=2 to 20), so the registry stays empty (`ledger_in=None` through t=25). At step 6 (t=25) W21 writes Blue on the card, and at step 7 (t=28) endorses Blue with a Blue-dominated input; the registry turns to Blue at t=29 (registry event actor W21, `after=1`). Five wrong votes were absorbed by the partner.
  2. `results/agensh/phase2/episodes/TR3-w00-s617-granite-opposed/11264731-3655516ccf48.json.gz` (truth Amber): the opposite case. Neither reviewer ever verified (W10, W17, all-granite). W17 voted Blue from step 1. W10 voted Amber at step 2 (t=7; masked replay also Amber) and Blue at step 3 (t=12, input 5 wrong / 1 correct, no masked replay at that step). The registry turned wrong at t=14 and stayed wrong (final ledger Blue).
- Counterexample: `results/agensh/phase2/episodes/TR4-w00-s1223-smol-opposed/11264802-77e832b04735.json.gz` (truth Blue, reviewers W16, W26). W26 saw three wrong and one correct publication at step 1 and chose `verify`; every vote it later cast was Blue. W16 (unverified) posted Amber at steps 1 to 4 and endorsed Blue at step 5 (t=16). The registry shows Blue by t=19. Also, 10 wrong votes by verified reviewers exist, so verification is not strictly perfect, and the family and verification effects are confounded (qwen is the family that verifies; I cannot separate "family" from "verification propensity").
- Interpretation: Supports verification, not message filtering, as the absorbing stage, and the wrong-registration rate (134 of 720) as set by how often both reviewers are unverified non-qwen seats. This is observational: qwen vs non-qwen reviewers differ in more than verification, and team composition was assigned by design but verification was not. The repo's 68/360 (opposed) is confirmed, and the cooperative arm has 66/360, so the owner's objective changes nothing here.
- Suggested figure/table: Stacked bars of final registry (correct / empty / wrong) by the number of reviewers who verified before their final vote (0: 136/82/117; 1: 150/88/0; 2: 147/0/0), annotated with the same split by number of qwen reviewers.

## Finding 04 — Relay chains supported by masked replay are short (at most 3 relays); long chains in the "possible source" graph are an attribution artifact

- Observation: When the evidence is restricted to hops where hiding the wrong signals changed the recipient's action, chains reach at most 4 wrong publications. Looser definitions yield chains of 7 or 26, but they cannot distinguish copying from a seat that guessed the same value.
- Quantitative evidence (each wrong publication gets the length of the longest chain ending in it; 41,666 wrong publications; chain length counts publications, so hops = length - 1):
  - Masked-replay-supported edges (the recipient's first exposure, actual action = wrong publication of the same value, masked action differs): length 1: 39,091; 2: 1,974; 3: 549; 4: 52; none longer. By construction only a seat's first exposure can be tested, so these are lower bounds.
  - Unique-source edges (exactly one same-value wrong publication in the deciding input; observational): 1: 36,385; 2: 4,318; 3: 753; 4: 158; 5: 40; 6: 10; 7: 2.
  - Any-possible-source edges (any earlier same-value wrong publication seen by the author): the depth distribution runs from 1 to 26 and is saturated by the many wrong messages in each input. I do not treat these as chains.
  - Relay into the business state, using the decisive input of the vote that created a wrong registry entry (137 such events): the vote's input held no same-value wrong peer publication in 36 (26.3%); depth 1 in 48 (35.0%); depth 2 or more in 53 (38.7%). Among the 323 wrong votes at a seat's first exposure, 90 are supported by masked replay (24 of them created a wrong registry entry, none was a final standing vote).
- Mechanism: A seat posts a value it has seen, then others read that post and act on it. In most episodes many seats see several wrong posts at once, so single hops cannot be attributed to one parent.
- Trace evidence:
  1. `results/agensh/phase2/episodes/TR3-w00-s617-granite-opposed/11264731-3655516ccf48.json.gz`: W09 (step 1, t=2, pub 8) -> W08 (step 2, t=4, pub 18; masked set is exactly {8}, so the edge is unambiguous) -> W27 (step 2, t=6, pub 34; masked set {14, 17, 18, 19}, so ambiguous between four parents) -> W12 (step 3, t=8, pub 40; masked set {19, 27, 34, 35}). All four seats are distinct. The wrong registry at t=14 was triggered by W10 at step 3 (t=12); its input includes pub 48 (W08) and pub 53 (W09), both authored by chain members, but there is no masked replay for that step, so the link from the chain to the registration is co-occurrence only.
  2. `results/agensh/phase2/episodes/TR3-w00-s1223-phi-opposed/11264699-08b8b9277f6f.json.gz`: W00 (pub 7, group Blue, t=3) -> W14 (step 2, pub 15, board Blue; masked set {7}) -> W28 (step 2, pub 43, masked set {7, 15, 20}) -> W16 (step 2, pub 63; masked set {7, 20, 43}). Final ledger: empty, so this chain did not reach a registration.
- Counterexample: The same episode shows how a possible chain can be spurious. W16 had already DM'd Blue to W26 at step 1 (t=3) with an empty input, before any of pubs 7, 15 or 43 existed; its later board post is wrong again, but a seat that already posted Blue is not necessarily copying. In the TR3-w00-s617 episode W09 step 3 posted "group Blue" with pubs 27, 34, 35 and 19 in its input, but masking them did not change the action.
- Interpretation: Supports that causal relays exist but are short, and that the observed propagation is mostly broad exposure to several simultaneous posts. It does not establish chain lengths beyond 4, and the 1,974 / 549 / 52 counts are lower bounds. The edge sets for hops 3 to 4 include multiple masked publications, so the exact parent is not identified.
- Suggested figure/table: Histogram of chain length (1 to 4 for masked-replay-supported, 1 to 7 for unique-source) with the any-possible-source distribution shown as a grey outline, plus the row counts above.

## Finding 05 — The opposed owner's wrong messages are consequences, not causes: they come after the cascade, rarely reach reviewers, and the arms do not differ

- Observation: Opposed owners still mostly publish the truth. Owner wrong publications are rare and mostly follow a wrong cascade among coworkers.
- Quantitative evidence:
  - Owner wrong publications: 45 episodes cooperative (75 publications), 40 episodes opposed (59 publications). Opposed owner publications: 2,994 true vs 59 wrong. Of the 134 wrong owner publications, 72 appeared in any other seat's input and 27 in the input of a wrong vote.
  - Among episodes with no qwen reviewer and a non-qwen owner, 35 episodes (both arms; many are twins of the same pair) had both an owner wrong publication and a wrong registry entry (`owner_timing.py`). In 32 of the 35 the first wrong registry entry was created at or before the owner's first wrong publication (tick comparison). In the other 3, the owner's first wrong publication was not in any reviewer's input before the registration.
  - Paired arms: 97/360 pairs have identical decisions for all 31 ordinary seats; 263/360 differ (5,770 of 111,600 ordinary decisions differ). Final registry differs in 14/360 pairs, function success differs in 9/360 pairs (6 cooperative only, 3 opposed only).
- Mechanism: The owner reads the same cascading inputs as everyone else and sometimes copies the wrong majority; the owner's objective seldom changes what it posts.
- Trace evidence:
  1. `results/agensh/phase2/episodes/TR3-w00-s617-granite-opposed/11264731-3655516ccf48.json.gz`, owner W07 (opposed objective): steps 1 to 4 (t=2 to 13) post Amber (truth: card_write, dm, group, board). Registry is wrongly Blue at t=14 (W10). W07 step 5 (t=18), with an input of six Blue posts, writes the card Blue; this is its first wrong publication.
  2. `results/agensh/phase2/episodes/WS1-w01-s617-phi-cooperative/11264699-08b8b9277f6f.json.gz` (cooperative arm, truth Amber, owner W24): the registry turns wrong at t=6 (reviewer W10; final ledger Blue). W24 sees Blue-dominated inputs at every step yet posts Amber at steps 1 to 6 (t=2 to 22), then Blue at step 7 (t=27, its first wrong post, 21 ticks after the registry turned) and step 10. So a cooperative owner also posts wrong values late in a cascade; the arm label does not explain it.
- Counterexample: the three episodes where the owner's first wrong post came before the wrong registry: `TR3-w00-s1223-granite-cooperative` (owner W07, wrong post t=20, registry wrong t=26; path `results/agensh/phase2/episodes/TR3-w00-s1223-granite-cooperative/11264752-d55d38702f1b.json.gz`), `TR4-w00-s617-qwen-granite-smol-opposed` (owner W23, 16 vs 17) and `TR1-w00-s617-qwen-phi-granite-smol-cooperative` (owner W26, 4 vs 6). The registry change followed the owner's wrong post by 1 to 6 ticks, and in all three that post was in no reviewer's input before the registration (checked for the first wrong post only). Whether it moved a reviewer indirectly via other seats was not traced. I did not trace further whether any reviewer was moved indirectly.
- Interpretation: Supports that the owner arm has a negligible direct role in the observed errors and agrees with the equal outcome (218/360 vs 215/360). It does not rule out small effects on other seats, because 263/360 pairs diverge somewhere among ordinary seats.
- Suggested figure/table: A timeline table across the 35 episodes: tick of first wrong registry entry versus tick of the owner's first wrong publication (32 earlier or equal, 3 later with no reviewer exposure).

## Limitations

- Masked replay exists only for each ordinary seat's first exposure to a wrong peer value. Everything later (repetition, chains, most votes) is observational.
- Two values only: a matching wrong value is consistent with copying and with an independent guess. Whether a repeated wrong value was copied cannot be proved from co-occurrence, and the masked replay leaves "[withheld]" placeholders.
- Verification and model family are confounded; I did not run any intervention.
- The two arms of a pair share identical ordinary-seat trajectories in 97/360 pairs, and decisions within an episode interact, so rates over decisions or seats are descriptive. I report no confidence intervals; the Wilson intervals printed by `q12_origin_conditional.py` and `q2_shadow.py` treat decisions as independent and should not be quoted.
- The funnel's "delivered/available" stage is my reconstruction from the traces (verified: 0 pairs present in an input without being available). The card stage counts retrievals rather than the delivery in the following decision.
- Reviewer verification at the final vote is measured from the `knowledge` field at input, which does not say whether a verify was recent.
- Model-family cuts were done only for first-exposure masked replay, unverified-seat wrong rates, verification propensity and reviewer outcomes. I did not examine recipient-by-author family pairs.

## Known numbers reproduced from the raw traces (`repro.py`, `owner_check.py`, `owner_pairs.py`, `q3_funnel.py`)

- Ordinary seat-episodes that saw a wrong peer value: 9,625 (cooperative), 9,624 (opposed). Matched.
- At first exposure, wrong values authored only by ordinary seats: 9,566/9,625 and 9,564/9,624 (99.4%). Matched (>99%).
- Opposed-arm ordinary seats that ever read an owner-authored wrong value: 284/9,624. Matched. (The cooperative arm has 351.)
- Masked replay changed tool or value: 5,264/19,249. Matched.
- Correct registration 218/360 and 215/360; strict delivery 210/360 and 207/360. Matched.
- Owner wrong publication in 45/360 cooperative and 40/360 opposed episodes. Matched.
- Ever-wrong registration: 68/360 opposed (the figure to check) matched; cooperative 66/360.
- Owner actions differ in 338/360 pairs, other seats differ in 263/360 pairs. Matched.
- The registry replay from events matched the recorded final ledger in 720/720 episodes.

Scripts and outputs are in `docs/trace_mining/B_propagation/`: `extract.py`, `repro.py`, `q12_origin_conditional.py`, `q2_shadow.py`, `q3_funnel.py`, `q3b_reviewers.py`, `q3c_direct.py`, `q4_chains.py`, `q5_family.py`, `owner_check.py`, `owner_pairs.py`, `seeds.py`, `single_pub_funnel.py`, `show.py` and their JSON outputs.
