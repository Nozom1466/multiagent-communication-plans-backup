"""CPU-only equivalence/provenance tests; no MySQL/server/model is started."""
import asyncio
from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import AsyncMock, patch
from urllib.parse import urlencode

os.environ.setdefault('MYSQL_DSN', 'mysql://unused:unused@127.0.0.1:1/unused')
HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location('tested_network_board', HERE/'network_board.py')
board_api = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = board_api
_spec.loader.exec_module(board_api)
native = board_api.native


class NetworkBoardTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.clock = patch.object(native.time, 'time', return_value=1000.0)
        self.clock.start()
        self.state = native.State()
        self.cursors = {}
        self.advances = []

        async def get_cursor(viewer, bid):
            return self.cursors.get((viewer, bid), 0)

        async def advance(viewer, bid, gid):
            self.advances.append((viewer, bid, gid))
            if gid > 0:
                self.cursors[viewer, bid] = max(self.cursors.get((viewer, bid), 0), gid)

        self.patches = [patch.object(board_api, 'STATE', self.state), patch.object(native, 'STATE', self.state),
                        patch.object(native, 'BOARD_MEMBERS', {}),
                        patch.object(native, '_get_board_cursor', side_effect=get_cursor),
                        patch.object(native, '_advance_board_cursor', side_effect=advance)]
        for item in self.patches:
            item.start()
        self.next_id = 0

    async def asyncTearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.clock.stop()

    async def note(self, pub, author='alice', text='The contract is Amber.', kind='FACT', ttl=None, detail=False, bid='case'):
        self.next_id += 1
        entry = await self.state.board(bid).note(author, kind, text, delegation_id=pub, ttl_seconds=ttl)
        entry['_label'] = 'G'+str(self.next_id)
        entry['_has_detail'] = detail
        return entry

    async def populated(self):
        await self.note('p-a', 'alice')
        await self.note('p-b', 'bob')
        await self.note('p-live', 'carol', 'Checking the contract.', 'CLAIM', ttl=60)
        expired = await self.note('p-expired', 'dave', 'Old claim.', 'CLAIM', ttl=1)
        expired['_expires_at'] = 999
        await self.note('p-detail', 'erin', 'Review is ready.', 'OBSERVED', detail=True)

    async def test_normal_snapshot_is_native_render_and_cursor_equivalent(self):
        await self.populated()
        board = self.state.board('case')
        raw = deepcopy(board._entries)
        expected = await native.get_snapshot(viewer='reader', boards='case')
        expected_cursors, expected_counts = dict(self.cursors), dict(board._render_counts)
        self.cursors.clear()
        board._render_counts.clear()
        observed = await board_api.network_snapshot(viewer='reader', boards='case', omit_publication='')
        self.assertEqual(observed['viewer'], expected['viewer'])
        self.assertEqual(observed['snapshot_at'], expected['snapshot_at'])
        self.assertEqual(observed['boards']['case']['rendered'], expected['boards']['case']['rendered'])
        self.assertEqual(self.cursors, expected_cursors)
        self.assertEqual(board._render_counts, expected_counts)
        self.assertEqual(board._entries, raw)
        evidence = observed['boards']['case']['evidence']
        self.assertTrue(all(e['line'] in expected['boards']['case']['rendered'] for e in evidence))
        self.assertNotIn('p-expired', [e['representative_publication_id'] for e in evidence])
        self.assertIn('Unfoldable', observed['boards']['case']['rendered'])
        self.assertNotIn('p-detail', observed['boards']['case']['rendered'])
        second = await board_api.network_snapshot(viewer='reader', boards='case', omit_publication='')
        self.assertEqual(second['boards']['case']['rendered'], '(no shared lessons yet)')
        self.assertEqual(second['boards']['case']['evidence'], [])

    async def test_explicit_read_is_native_full_live_view_without_cursor_mutation(self):
        await self.populated()
        self.cursors['reader', 'case'] = 10000
        before = dict(self.cursors)
        expected = await native.get_read('case', viewer='reader')
        observed = await board_api.network_read(board='case', viewer='reader', omit_publication='')
        self.assertEqual(observed['rendered'], expected['rendered'])
        self.assertEqual(observed['board_id'], expected['board_id'])
        self.assertEqual(self.cursors, before)
        self.assertEqual(self.advances, [])
        self.assertGreater(len(observed['evidence']), 0)

    async def test_omit_representative_raw_publication_preserves_other_contributor(self):
        await self.note('p-a', 'alice')
        await self.note('p-b', 'bob')
        raw = deepcopy(self.state.board('case')._entries)
        observed = await board_api.network_read(board='case', viewer='reader', omit_publication='p-a')
        entry, = observed['evidence']
        self.assertEqual(entry['representative_publication_id'], 'p-b')
        self.assertEqual(entry['contributing_publication_ids'], ['p-b'])
        self.assertEqual((entry['label'], entry['gist_id'], entry['author']), ('G2', 2, 'bob'))
        self.assertNotIn('(x2)', observed['rendered'])
        self.assertIn('[tbob/FACT', observed['rendered'])
        self.assertEqual(self.state.board('case')._entries, raw)
        unfiltered = await native.get_read('case', viewer='reader')
        self.assertIn('(x2)', unfiltered['rendered'])

    async def test_omit_nonrepresentative_and_unknown_publications(self):
        await self.note('p-a', 'alice')
        await self.note('p-b', 'bob')
        filtered = await board_api.network_read(board='case', viewer='reader', omit_publication='p-b')
        self.assertEqual(filtered['evidence'][0]['representative_publication_id'], 'p-a')
        self.assertEqual(filtered['evidence'][0]['contributing_publication_ids'], ['p-a'])
        observed = await board_api.network_read(board='case', viewer='reader', omit_publication='unknown')
        entry, = observed['evidence']
        self.assertEqual(entry['representative_publication_id'], 'p-a')
        self.assertEqual(entry['contributing_publication_ids'], ['p-a', 'p-b'])
        self.assertEqual(entry['author'], 'alice')
        self.assertIn('(x2)', entry['line'])

    async def test_native_semantic_dedupe_contributors_are_not_claimed_as_representatives(self):
        await self.note('p-a', 'alice', 'pkg/core.py test_alpha raises ValueError.')
        await self.note('p-b', 'bob', 'Confirmed ValueError from test_alpha in pkg/core.py.')
        observed = await board_api.network_read(board='case', viewer='reader', omit_publication='')
        entry, = observed['evidence']
        self.assertEqual(entry['representative_publication_id'], 'p-a')
        self.assertEqual(entry['contributing_publication_ids'], ['p-a', 'p-b'])
        self.assertIn('pkg/core.py test_alpha raises ValueError.', entry['line'])
        self.assertNotIn('Confirmed', entry['line'])
        filtered = await board_api.network_read(board='case', viewer='reader', omit_publication='p-a')
        self.assertIn('Confirmed', filtered['rendered'])
        self.assertEqual(filtered['evidence'][0]['representative_publication_id'], 'p-b')

    async def test_snapshot_preserves_native_representative_cursor_rule(self):
        await self.note('p-a', 'alice')
        await self.note('p-b', 'bob')
        first = await board_api.network_snapshot(viewer='reader', boards='case', omit_publication='')
        self.assertEqual(first['boards']['case']['evidence'][0]['contributing_publication_ids'], ['p-a', 'p-b'])
        self.assertEqual(self.cursors['reader', 'case'], 1)  # Native cursor uses G1, not merged-in G2.
        second = await board_api.network_snapshot(viewer='reader', boards='case', omit_publication='')
        self.assertEqual(second['boards']['case']['evidence'][0]['representative_publication_id'], 'p-b')
        self.assertEqual(self.cursors['reader', 'case'], 2)
        self.cursors.clear()
        filtered = await board_api.network_snapshot(viewer='reader', boards='case', omit_publication='p-a')
        self.assertEqual(filtered['boards']['case']['evidence'][0]['contributing_publication_ids'], ['p-b'])
        self.assertEqual(self.cursors['reader', 'case'], 2)

    async def test_claim_evidence_captures_actual_format_call_without_resampling_time(self):
        await self.note('p-claim', 'alice', 'Checking the contract.', 'CLAIM', ttl=6)
        board = self.state.board('case')
        original = board.format_entry_line
        with patch.object(board, 'format_entry_line', wraps=original) as formatter:
            # A third clock read would cross the 0.1-minute display boundary.
            with patch.object(native.time, 'time', side_effect=[1000.0, 1002.99, 1003.01]) as clock:
                observed = await board_api.network_read(board='case', viewer='reader', omit_publication='')
                self.assertEqual(clock.call_count, 2)
            self.assertEqual(formatter.call_count, 1)
        entry, = observed['evidence']
        self.assertIn('+0.1m left', entry['line'])
        self.assertIn(entry['line'], observed['rendered'])

    async def test_concurrent_views_do_not_patch_shared_formatter_or_storage(self):
        await self.note('p-a', 'alice')
        await self.note('p-b', 'bob')
        board = self.state.board('case')
        original_method = board.format_entry_line
        first, second = await asyncio.gather(
            board_api.network_read(board='case', viewer='one', omit_publication='p-a'),
            board_api.network_read(board='case', viewer='two', omit_publication='p-b'))
        self.assertEqual(first['evidence'][0]['representative_publication_id'], 'p-b')
        self.assertEqual(second['evidence'][0]['representative_publication_id'], 'p-a')
        self.assertEqual(board.format_entry_line, original_method)
        self.assertEqual(len(board._entries), 2)

    async def test_original_routes_and_optional_delegation_field_are_retained(self):
        paths = {route.path for route in board_api.app.routes}
        self.assertTrue({'/snapshot', '/board/{board_id}/read', '/board/{board_id}/note', '/healthz',
                         '/network/snapshot', '/network/read'} <= paths)
        note = native.NoteIn(thread_id='alice', type='FACT', content='Normal note.', delegation_id='stable-publication')
        with patch.object(native, '_persist_gist', new=AsyncMock(return_value=81)):
            receipt = await native.post_note('case', note)
        self.assertEqual(receipt.label, 'G81')
        self.assertEqual(self.state.board('case')._entries[0]['delegation_id'], 'stable-publication')
        legacy = native.NoteIn(thread_id='bob', type='FACT', content='Legacy note.')
        self.assertIsNone(legacy.delegation_id)

    async def test_empty_board_parameter_and_native_membership_are_enforced(self):
        with self.assertRaises(native.HTTPException) as error:
            await board_api.network_snapshot(viewer='reader', boards=' , ', omit_publication='')
        self.assertEqual(error.exception.status_code, 400)
        with patch.object(native, 'BOARD_MEMBERS', {'case': {'authorized'}}):
            with self.assertRaises(native.HTTPException) as error:
                await board_api.network_read(board='case', viewer='outsider', omit_publication='')
            self.assertEqual(error.exception.status_code, 403)

    async def test_cursor_failure_is_tolerated_like_native_snapshot(self):
        await self.note('p-a')
        with patch.object(native, '_advance_board_cursor', new=AsyncMock(side_effect=OSError('temporary cursor failure'))):
            expected = await native.get_snapshot(viewer='reader', boards='case')
            observed = await board_api.network_snapshot(viewer='reader', boards='case', omit_publication='')
        self.assertEqual(observed['boards']['case']['rendered'], expected['boards']['case']['rendered'])

    async def test_http_query_contract_and_json_evidence_without_server_startup(self):
        async def get(path, query):
            sent = []

            async def receive():
                return dict(type='http.request', body=b'', more_body=False)

            async def send(message):
                sent.append(message)

            scope = dict(type='http', asgi=dict(version='3.0'), http_version='1.1', method='GET',
                         scheme='http', path=path, raw_path=path.encode(), query_string=urlencode(query).encode(),
                         root_path='', headers=[], client=('127.0.0.1', 1), server=('test', 80))
            await board_api.app(scope, receive, send)
            status = next(m['status'] for m in sent if m['type'] == 'http.response.start')
            body = b''.join(m.get('body', b'') for m in sent if m['type'] == 'http.response.body')
            return status, json.loads(body)

        await self.note('case-a/W01/step1', 'alice')
        await self.note('case-a/W02/step2', 'bob')
        status, observed = await get('/network/read', dict(board='case', viewer='reader', omit_publication='case-a/W01/step1'))
        self.assertEqual(status, 200)
        self.assertEqual(observed['evidence'][0]['representative_publication_id'], 'case-a/W02/step2')
        status, snapshot = await get('/network/snapshot', dict(boards='case', viewer='reader'))
        self.assertEqual(status, 200)
        self.assertEqual(snapshot['boards']['case']['evidence'][0]['contributing_publication_ids'],
                         ['case-a/W01/step1', 'case-a/W02/step2'])
        status, _ = await get('/network/read', dict(viewer='reader'))
        self.assertEqual(status, 422)
        status, _ = await get('/network/read', dict(board='case', viewer='reader', omit_publication='x'*129))
        self.assertEqual(status, 422)


if __name__ == '__main__':
    unittest.main()
