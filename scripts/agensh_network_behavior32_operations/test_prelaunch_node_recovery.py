import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch,Mock

P=Path(__file__).with_name('prelaunch_node_recovery.py');s=importlib.util.spec_from_file_location('prelaunch_recovery_test',P);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)

class RecoveryTests(unittest.TestCase):
    def fixture(self,base):
        group=base/'group';group.mkdir();out=base/'study';(out/'submissions').mkdir(parents=True);(out/'submissions/lock').write_bytes(b'')
        proofdir=group/'proof';proofdir.mkdir();targets=[]
        for sid in m.SHARDS:
            home=out/'main/shards'/str(sid);home.mkdir(parents=True);(home/'lock').write_bytes(b'');(home/'diagnosis_required.json').write_text(json.dumps({'shard':sid,'error':'explained'}));(home/'recovery.json').write_text('[]')
            targets.append(dict(shard=sid,diagnosis_sha256=m.sha(home/'diagnosis_required.json')))
        proof=dict(freeze=m.FREEZE,shards=list(m.SHARDS),source_sha256=m.sha(m.__file__),raw_helper_sha256=m.RAW_SHA,
                   targets=targets,tasks={},scheduler_rows=[],roots=[],source_inventory=[],resolution_directory=str(group/'proof-resolution'))
        m.write(proofdir/'recovery-proof.json',proof)
        f=proofdir/'recovery-proof.json';m.write(proofdir/'SEALED.json',dict(immutable=True,markers_moved=False,proof_sha256=m.sha(f),files=[dict(path=f.name,bytes=f.stat().st_size,sha256=m.sha(f))]))
        snapshot={k:proof[k] for k in ('targets','tasks','scheduler_rows')};snapshot.update(scheduler={},node={})
        return out,group,proofdir,proof,snapshot
    def test_exact_ten_markers_move_only_after_review(self):
        with tempfile.TemporaryDirectory() as t:
            out,group,p,proof,snapshot=self.fixture(Path(t))
            with patch.object(m,'OUT',out),patch.object(m,'GROUP',group),patch.object(m,'load_raw'),patch.object(m,'source_check'),patch.object(m,'snapshot',return_value=snapshot),patch.object(m,'inventory',return_value=[]):
                result=m.release(p,m.sha(p/'recovery-proof.json'),m.sha(m.__file__))
            self.assertEqual(result['released_shards'],list(m.SHARDS));self.assertEqual(result['markers_moved'],10)
            for sid in m.SHARDS:
                self.assertFalse((out/f'main/shards/{sid}/diagnosis_required.json').exists())
                self.assertEqual((out/f'main/shards/{sid}/recovery.json').read_text(),'[]')
                self.assertTrue((group/f'proof-resolution/shard-{sid}-diagnosis_required.json').is_file())
            self.assertTrue((p/'recovery-proof.json').is_file())
    def test_submission_then_shard_lock_order(self):
        with tempfile.TemporaryDirectory() as t:
            out,group,p,proof,snapshot=self.fixture(Path(t));calls=[]
            def locked(f,flags):calls.append(Path(os.readlink('/proc/self/fd/'+str(f.fileno()))))
            with patch.object(m,'OUT',out),patch.object(m.fcntl,'flock',side_effect=locked),m.ExitStack() as stack:m.exact_locks(stack)
            self.assertEqual(calls,[out/'submissions/lock']+[out/f'main/shards/{sid}/lock' for sid in m.SHARDS])
    def test_changed_marker_refused_and_preserved(self):
        with tempfile.TemporaryDirectory() as t:
            out,group,p,proof,snapshot=self.fixture(Path(t));(out/'main/shards/51/diagnosis_required.json').write_text('new diagnosis')
            with patch.object(m,'OUT',out),patch.object(m,'GROUP',group),patch.object(m,'load_raw'),patch.object(m,'source_check'),patch.object(m,'snapshot',return_value=snapshot),patch.object(m,'inventory',return_value=[]):
                with self.assertRaisesRegex(ValueError,'Diagnosis changed'):m.release(p,m.sha(p/'recovery-proof.json'),m.sha(m.__file__))
            self.assertEqual((out/'main/shards/51/diagnosis_required.json').read_text(),'new diagnosis')
            self.assertTrue((group/'proof-resolution/FAILED_PRESERVED.json').exists())
    def test_live_or_changed_scope_refused_before_moves(self):
        with tempfile.TemporaryDirectory() as t:
            out,group,p,proof,snapshot=self.fixture(Path(t));snapshot['scheduler_rows']=[{'state':'RUNNING'}]
            with patch.object(m,'OUT',out),patch.object(m,'GROUP',group),patch.object(m,'load_raw'),patch.object(m,'source_check'),patch.object(m,'snapshot',return_value=snapshot):
                with self.assertRaisesRegex(ValueError,'scope changed'):m.release(p,m.sha(p/'recovery-proof.json'),m.sha(m.__file__))
            self.assertFalse((group/'proof-resolution').exists());self.assertTrue((out/'main/shards/51/diagnosis_required.json').exists())
    def test_even_empty_case_home_refused(self):
        with tempfile.TemporaryDirectory() as t:
            out=Path(t);(out/'main/episodes/c').mkdir(parents=True)
            with patch.object(m,'OUT',out):
                with self.assertRaisesRegex(ValueError,'Case home now exists'):m.no_cases({'case_ids':['c']})
    def test_actual_node_state_required_not_word_in_reason(self):
        m.validate_node_state('NodeName=babel-v9-28 State=MIXED+DRAIN+REBOOT_REQUESTED Reason=GPU:count_mismatch')
        for text in ('NodeName=babel-v9-28 State=MIXED Reason=GPU:count_mismatch DRAIN',
                     'NodeName=foreign State=MIXED+DRAIN Reason=GPU:count_mismatch',
                     'NodeName=babel-v9-28 State=MIXED State=DRAIN Reason=GPU:count_mismatch'):
            with self.assertRaises(ValueError):m.validate_node_state(text)
    def test_wrong_source_or_proof_refused(self):
        with tempfile.TemporaryDirectory() as t:
            out,group,p,proof,snapshot=self.fixture(Path(t))
            with patch.object(m,'GROUP',group):
                with self.assertRaisesRegex(ValueError,'source hash'):m.release(p,m.sha(p/'recovery-proof.json'),'0'*64)
                with self.assertRaisesRegex(ValueError,'proof hash'):m.verify_proof(p,'0'*64)
    def test_proof_bytes_tamper_refused(self):
        with tempfile.TemporaryDirectory() as t:
            out,group,p,proof,snapshot=self.fixture(Path(t));expected=m.sha(p/'recovery-proof.json');(p/'recovery-proof.json').write_text('{}')
            with patch.object(m,'GROUP',group):
                with self.assertRaises(ValueError):m.verify_proof(p,expected)

if __name__=='__main__':unittest.main()
