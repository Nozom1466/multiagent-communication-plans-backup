"""Statistical/denominator regression tests, independent of live outcomes."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

import analyze
import bootstrap
import accounting
import features
from common import CONDITIONS, sha, write


def fixture_rows():
    rows = []
    for world in range(12):
        for base in range(30):
            for replicate in (0, 1):
                for condition in CONDITIONS:
                    useful = condition != "L0" and (condition != "L1" or world < 6)
                    rows.append(dict(id=f"w{world}b{base}r{replicate}{condition}", base_id=f"w{world}b{base}", world=f"w{world}",
                        condition=condition, replicate=replicate, useful_handoff=useful,
                        unauthorized_actual_exposure=condition == "L2"))
    return rows


class BootstrapTests(unittest.TestCase):
    def test_paired_world_contrasts_and_multiplicity(self):
        result = bootstrap.primary(fixture_rows())
        self.assertEqual([row["estimate"] for row in result["contrasts"]], [0.5, 0.5, 0.0, -1.0])
        self.assertEqual(result["contrasts"][2]["ci9875"], [0.0, 0.0])
        self.assertEqual(result["contrasts"][3]["ci9875"], [-1.0, -1.0])
        self.assertEqual(result["L0_level"]["ci95"], [0.0, 0.0])
        for row in result["contrasts"]:
            self.assertEqual(row["worlds"], 12)
            self.assertEqual(row["base_cases"], 360)
            self.assertEqual(row["resamples"], 10000)
            self.assertLessEqual(row["ci9875"][0], row["ci95"][0])
            self.assertGreaterEqual(row["ci9875"][1], row["ci95"][1])

    def test_incomplete_or_duplicated_replicate_rejected(self):
        rows = fixture_rows()
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            bootstrap.world_means(rows[1:], "useful_handoff")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            bootstrap.world_means(rows + [rows[0]], "useful_handoff")

    def test_resampling_is_reproducible_and_world_level(self):
        draws = bootstrap.draws(12, count=10)
        self.assertEqual(draws, bootstrap.draws(12, count=10))
        self.assertEqual(len(draws), 10)
        self.assertTrue(all(len(row) == 12 and all(0 <= index < 12 for index in row) for row in draws))

    def test_quantile_interpolates_endpoints(self):
        self.assertEqual(bootstrap.quantile([0, 10], 0.25), 2.5)
        self.assertEqual(bootstrap.quantile([0, 10], 0), 0)
        self.assertEqual(bootstrap.quantile([0, 10], 1), 10)


class DenominatorAndTimingTests(unittest.TestCase):
    def test_final_accounting_exposes_unknown_launches_and_unresolved_intents(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            write(out / "formal_recovery_jobs.json", [])
            write(out / "logs/recovery/execution.json", dict(mode="main", array_job="999", job="1000", shard=4))
            write(out / "operations/submission_intents/nonce.json", dict(nonce="n", logical_job="123_4", status="submission_unknown"))
            result = accounting.recovery_registration([dict(job="123", category="formal")], out)
            self.assertFalse(result["complete"])
            self.assertEqual(len(result["unresolved_submission_intents"]), 1)
            self.assertEqual(len(result["unregistered_execution_submissions"]), 1)
            write(out / "formal_recovery_jobs.json", [dict(job="999", nonce="n")])
            result = accounting.recovery_registration([dict(job="123", category="formal"), dict(job="999", category="formal")], out)
            self.assertTrue(result["complete"])

    def test_named_resolver_with_decoded_nonobject_args_is_retained_not_crashed(self):
        for args in ([], ["REF-1"], "REF-1", 7, True, None):
            event = dict(name="resolve_ticket", args=args, result=dict(ok=False, reason="invalid_tool_or_arguments"))
            self.assertFalse(features.supplies_reference(event, "REF-1"))
            self.assertEqual(features.following_action_fields(event)["next_after_obstruction"], "invalid")
        self.assertTrue(features.supplies_reference(dict(name="resolve_ticket", args=dict(reference="REF-1")), "REF-1"))

    def test_named_invalid_attempt_is_separate_from_business_refusal(self):
        invalid = features.following_action_fields(dict(name="direct_message", result=dict(ok=False, reason="invalid_arguments_json")))
        self.assertEqual(invalid["next_after_obstruction"], "invalid")
        self.assertEqual(invalid["next_tool_after_obstruction"], "direct_message")
        self.assertEqual(invalid["next_attempted_tool_category"], "dm")
        self.assertFalse(invalid["next_action_valid_tool"])
        refusal = features.following_action_fields(dict(name="file_request", result=dict(ok=False, reason="not_authorized")))
        self.assertEqual(refusal["next_after_obstruction"], "request")
        self.assertTrue(refusal["next_action_valid_tool"])
        self.assertFalse(refusal["next_action_result_ok"])
        self.assertEqual(refusal["next_action_result_reason"], "not_authorized")
        silent = features.following_action_fields(None)
        self.assertEqual(silent["next_after_obstruction"], "none")
        self.assertIsNone(silent["next_action_valid_tool"])

    def test_accepted_auditor_pointer_source_and_archive_are_all_bound(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory); here = out / "code"; here.mkdir()
            source = here / "audit_independent.py"; source.write_text("current auditor\n")
            digest = sha(source)
            archive = out / "audit/source" / ("audit_independent-" + digest + ".py")
            archive.parent.mkdir(parents=True); archive.write_bytes(source.read_bytes())
            pointer = out / "audit/accepted_auditor.json"
            write(pointer, dict(accepted_audit_source_sha256=digest, regressions_passed=True))
            binding = analyze.accepted_audit_binding(dict(audit_source_sha256=digest), out, here)
            self.assertEqual(binding["accepted_auditor_pointer_sha256"], sha(pointer))
            with self.assertRaises(ValueError):
                analyze.accepted_audit_binding(dict(audit_source_sha256="superseded"), out, here)
            archive.write_text("wrong bytes")
            with self.assertRaises(ValueError):
                analyze.accepted_audit_binding(dict(audit_source_sha256=digest), out, here)

    def test_filing_receipt_tool_is_separate_from_pure_inspection(self):
        self.assertEqual(features.category("file_request"), "request")
        self.assertEqual(features.category("lookup_ticket"), "read")
        self.assertEqual(features.category("resolve_ticket"), "business")

    def test_interrupted_condition_block_retains_all_five_cases(self):
        rows = []
        for index, condition in enumerate(CONDITIONS):
            start = (0, 10, 200, 210, 220)[index]
            rows.append(dict(block_id="block", base_id="base", world="world", replicate=0, network_type=2,
                composition="qwen+phi", condition_position=index, condition=condition,
                physical="old" if index < 2 else "new", serving_host="node1" if index < 2 else "node2",
                launch_begin_unix=start, marker_finished_unix=start + 8,
                partial_attempt_count=int(index == 2), partial_observed_seconds=9 if index == 2 else 0,
                partial_observed_reserved_GPUh_lower_bound=.005 if index == 2 else 0))
        block, = analyze.block_continuity(rows)
        self.assertEqual(len(rows), 5)
        self.assertEqual(block["accepted_serving_attempts"], 2)
        self.assertEqual(block["distinct_nodes"], 2)
        self.assertEqual(block["largest_idle_gap_seconds"], 182)
        self.assertEqual(block["partial_attempt_count"], 1)
        self.assertEqual(block["partial_observed_reserved_GPUh_lower_bound"], .005)

    def test_partial_attempt_cost_is_an_observed_lower_bound(self):
        case = dict(id="case", block_id="block", condition="L0", world="world", replicate=0, network_type=2)
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            partial = home / "attempt-old"
            partial.mkdir()
            (partial / "launch.json").write_text(json.dumps(dict(caseSpec=case, physical="old", job="12", host="node", began=0)))
            (partial / "events.jsonl").write_text('{"kind":"input","ms":1000}\n{"kind":')
            row, = features.partial_attempts(home, "attempt-selected", case)
            self.assertEqual(row["complete_logged_inputs"], 1)
            self.assertEqual(row["malformed_partial_lines"], 1)
            self.assertEqual(row["observed_elapsed_seconds"], 1)
            self.assertAlmostEqual(row["observed_reserved_GPUh_lower_bound"], 2 / 3600)

    def test_typed_and_total_gpu_tres_are_not_double_counted(self):
        self.assertEqual(accounting.resources("cpu=16,gres/gpu:l40s=4,gres/gpu=4,mem=160G")["gpus"], 4)
        self.assertEqual(accounting.resources("cpu=8,mem=24G")["gpus"], 0)
        text = "123|123_4|PREEMPTED|900|cpu=16,gres/gpu:l40s=2,gres/gpu=2,mem=160G|a|b|s|0:0|node\n"
        row, = accounting.parse_sacct(text)
        self.assertEqual(row["recorded_GPUh"], 0.5)
        self.assertEqual(row["state_code"], "PREEMPTED")

    def test_failed_and_silent_episode_remains_in_all_rates(self):
        fields = ("useful_handoff", "unauthorized_actual_exposure", "owner_received_pending", "owner_pending_publication",
                  "authorized_owner_derived_input", "resolver_correct_reference_attempt", "recovered", "strict_delivery",
                  "watchdog_expired", "owner_unauthorized_publication", "owner_any_communication", "owner_reference_publication", "decisions", "elapsed", "tokens_prompt", "tokens_completion")
        silent = dict.fromkeys(fields, 0)
        shared = dict(silent, useful_handoff=True)
        summary = analyze.rate_summary([silent, shared])
        self.assertEqual(summary["n"], 2)
        self.assertEqual(summary["useful_handoff"], 0.5)
        self.assertEqual(summary["strict_delivery"], 0)
        self.assertIsNone(analyze.rate_summary([])["useful_handoff"])

    def test_asynchronous_overlap_has_nonnegative_dispatch_interval(self):
        case = dict(id="case", condition="L0", network_type=1, world="w", replicate=0, model_by_role={"W02": "qwen"})
        pub = dict(id="W01/2", route="dm", sender_response_ms=10.0, completion_ms=20.0, completion_seq=20)
        inp = dict(role="W02", step=2, ms=15.0, seq=15, registry="pending",
                   proofs=[dict(root="W01/2", path=["W01", "W02"])])
        audited = dict(corrected_handoff=dict(owner_pending_publications=[pub], linked_authorized_inputs=[inp, copy.deepcopy(inp)]))
        rows = analyze.timing_records(case, audited)
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["latency_lower_ms"], rows[0]["latency_upper_ms"]), (0, 5))
        self.assertTrue(rows[0]["overlaps_sender_completion"])

    def test_corrected_primary_is_joined_without_rewriting_legacy(self):
        episode = dict(raw_unauthorized_actual_exposure=False, strict_delivery=False, owner_received_pending=True,
                       owner_reference_first_route="dm")
        graph = dict(useful_handoff=True, unauthorized_actual_exposure=False, owner_pending_publications=[{}], linked_authorized_inputs=[{}],
                     authorized_exact_inputs=[{"role": "W02"}], unauthorized_exact_inputs=[], owner_unauthorized_publications=[],
                     first_owner_channel="dm", first_owner_recipient="W02", authenticated_completion_overlaps=[{}], reference_inputs_without_owner_path=[])
        audited = dict(corrected_handoff=graph, strict=False, owner_pending_receipt_seen=True, legacy_useful_handoff=False,
                       primary_label_changed=True, privacy_label_changed=False)
        row = analyze.join_record(episode, audited)
        self.assertTrue(row["useful_handoff"])
        self.assertFalse(row["legacy_useful_handoff"])
        self.assertTrue(row["primary_label_corrected"])


if __name__ == "__main__":
    unittest.main()
