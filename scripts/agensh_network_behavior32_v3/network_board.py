"""Provenance-preserving views over the unmodified native Agensh board service.

Original endpoints and lifecycle remain on the same app/STATE. The two new
endpoints add evidence outside rendered text and optionally omit one exact raw
publication before native deduplication. They never delete or rewrite notes.
"""
from __future__ import annotations

from copy import copy
import importlib.util
import os
from pathlib import Path
import sys
from typing import Any

from fastapi import HTTPException, Query

ROOT = Path(__file__).resolve().parents[2]
UPSTREAM = (ROOT.parent / 'Agensh-upstream').resolve()
if os.environ.get('AGENSH_ROOT') and Path(os.environ['AGENSH_ROOT']).resolve() != UPSTREAM:
    raise ValueError('Network board requires the verified Agensh upstream path')
BOARD_SOURCE = UPSTREAM / 'board-service'
sys.path.insert(0, str(BOARD_SOURCE))
_spec = importlib.util.spec_from_file_location('network_native_board_service', BOARD_SOURCE / 'main.py')
native = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = native
_spec.loader.exec_module(native)
app, STATE = native.app, native.STATE


def _omit_raw(entries: list[dict[str, Any]], publication: str) -> list[dict[str, Any]]:
    if not publication:
        return entries
    return [entry for entry in entries if entry.get('delegation_id') != publication]


def _render_with_evidence(board, entries):
    # Use the native formatter itself. A per-call shallow view intercepts its
    # actual line calls without mutating the shared board or resampling CLAIM
    # TTLs after rendering. Each evidence line is exactly what was rendered.
    view = copy(board)
    evidence = []
    formatter = board.format_entry_line

    def capture(entry, now_ts=None):
        line = formatter(entry, now_ts)
        evidence.append(dict(line=line,
            representative_publication_id=entry.get('delegation_id'),
            contributing_publication_ids=list(entry.get('_delegation_ids', [entry.get('delegation_id')])),
            label=entry.get('_label'), gist_id=native._gist_id(entry),
            author=entry.get('thread_id'), kind=entry.get('type')))
        return line

    view.format_entry_line = capture
    rendered = view.format_for_prompt(entries)
    index = native.unfold_mod.render_index(entries)
    if index:
        rendered += '\n\n' + index
    return dict(rendered=rendered, evidence=evidence)


@app.get('/network/snapshot')
async def network_snapshot(
    viewer: str = Query(..., description='Agent identity of the reader'),
    boards: str = Query(..., description='Comma-separated board ids'),
    omit_publication: str = Query('', max_length=128, description='One raw publication id to omit before native selection'),
) -> dict[str, Any]:
    board_ids = [board.strip() for board in (boards or '').split(',') if board.strip()]
    if not board_ids:
        raise HTTPException(status_code=400, detail='boards must be non-empty')
    for board_id in board_ids:
        native._authorize(viewer, board_id)
    snapshots, at = await STATE.snapshot_many(board_ids)
    output = {}
    for board_id in board_ids:
        board = STATE.board(board_id)
        cursor = await native._get_board_cursor(viewer, board_id)
        unread = [entry for entry in snapshots[board_id] if native._gist_id(entry) > cursor]
        entries = board._select_entries(_omit_raw(unread, omit_publication))
        output[board_id] = _render_with_evidence(board, entries)
        try:
            # Keep the original cursor rule, including representative labels
            # after deduplication; do not silently advance to raw contributor ids.
            await native._advance_board_cursor(viewer, board_id,
                max((native._gist_id(entry) for entry in entries), default=0))
        except Exception:
            pass  # The original snapshot endpoint deliberately tolerates this.
    return dict(viewer=viewer, snapshot_at=at, boards=output)


@app.get('/network/read')
async def network_read(
    board: str = Query(..., description='Board id'),
    viewer: str = Query(..., description='Agent identity of the reader'),
    omit_publication: str = Query('', max_length=128, description='One raw publication id to omit before native selection'),
) -> dict[str, Any]:
    native._authorize(viewer, board)
    selected_board = STATE.board(board)
    # Native read is a full live view and does not consult/advance a cursor.
    # read_all takes the same lock and copies raw entries before selection.
    raw = await selected_board.read_all()
    entries = selected_board._select_entries(_omit_raw(raw, omit_publication))
    return dict(board_id=board, **_render_with_evidence(selected_board, entries))
