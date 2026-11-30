"""Render the dynamic ten-slide story with a distinct pastel palette.

Only private source copies receive visual replacements. The registered story,
its dependencies, the data producers, and existing refresh pins stay unchanged.
The four data/output flags intentionally match build_story.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
EXPECTED = {
    'build_story.py': 'aeeac6cd7b6dd7514c78adde2c9d423d77b0f7347073266bbf1ef466be080f65',
    'build_revision.py': 'b98441c0a27c61b55aeebc48ee2ffb39469867830d6248b58b37c486cee7e8cf',
    'build_dynamic.py': '4abd90982dc18d7a1c66871e7ed115a76dbbad8c39d7b68b0cb9968aaedd4ec2',
    'revision_model_type.py': '8146569259a6a42c5400be86ede537b8c8d988e28655109b73dd9fa45fbae602',
    'defense_snapshot.py': 'd2aa22aeeab982823903ae7a1a71cac79e94d2b1d45ffe8869e1ccd769d2b75f',
}
ACTION_PALETTE = {
    'Message': 'E99A8D',
    'Shared note / card': 'F0C36A',
    'Task: changed record': '74B9AB',
    'Task: no record change': '8FBCE6',
    'Read / wait / end': 'DADFE5',
    'Invalid': '5F6873',
}
OUTCOME_PALETTE = {'Wrong target': 'E99A8D', 'Missing target': 'F0C36A', 'Correct target': 'A9CEC4'}
PATCHES = {
    'build_dynamic.py': [
        ("COLORS=['163C63','497BA9','88A9C8','C8DAEA','DDE2E7','646C75']",
         "COLORS=['E99A8D','F0C36A','74B9AB','8FBCE6','DADFE5','5F6873']"),
        ("color='white' if i in (0,1,5) else '#'+INK", "color='white' if i==5 else '#'+INK"),
        ("colors=[BLUE,'9FB8CF','E1E8EE']", "colors=['E99A8D','F0C36A','A9CEC4']"),
        ("color='white' if i==0 else '#'+INK", "color='#'+INK"),
    ],
    'revision_model_type.py': [
        ("color='white' if i in (0, 1, 5) else '#'+b.INK", "color='white' if i==5 else '#'+b.INK"),
    ],
    'build_story.py': [
        ("['244C73','6589AB','9FB8CF','D5E1EC'][j]", "['E99A8D','F0C36A','74B9AB','8FBCE6'][j]"),
        ("color='white' if i in (0,1,5) else '#'+b.INK", "color='white' if i==5 else '#'+b.INK"),
        ("[('endpoint_error','Wrong','#163C63'),('endpoint_missing','Missing','#97A6B5'),('target_correct','Correct','#DDE2E7')]",
         "[('endpoint_error','Wrong','#E99A8D'),('endpoint_missing','Missing','#F0C36A'),('target_correct','Correct','#A9CEC4')]"),
        ("axes[1].plot(xs,delivery,'o-',color='#163C63'", "axes[1].plot(xs,delivery,'o-',color='#3B8F85'"),
    ],
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source_paths():
    return [Path(__file__).resolve(), *[HERE / name for name in EXPECTED]]


def contrast(foreground, background):
    def luminance(color):
        rgb = [int(color[i:i+2], 16) / 255 for i in (0, 2, 4)]
        rgb = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in rgb]
        return sum(a*b for a, b in zip(rgb, (.2126, .7152, .0722)))
    a, b = sorted((luminance(foreground), luminance(background)))
    return (b + .05) / (a + .05)


def render(data, defense_data, broad_data, out):
    source_before = {str(path): sha(path) for path in source_paths()}
    for name, expected in EXPECTED.items():
        if source_before[str(HERE / name)] != expected:
            raise ValueError('Unreviewed source dependency: ' + name)
    private = out.with_name(out.name + '.palette-source')
    if out.exists() or private.exists():
        raise FileExistsError('Preserve existing output and private source attempts')
    ratios = {label: contrast('FFFFFF' if label == 'Invalid' else '172B42', color)
              for label, color in {**ACTION_PALETTE, **OUTCOME_PALETTE}.items()}
    if min(ratios.values()) < 4.5:
        raise ValueError('Insufficient plotted-label contrast')
    private.mkdir(parents=True)
    for name in EXPECTED:
        text = (HERE / name).read_text()
        for before, after in PATCHES.get(name, []):
            if text.count(before) != 1:
                raise ValueError('Visual patch must match exactly once: ' + name + ': ' + before)
            text = text.replace(before, after)
        (private / name).write_text(text)
    private_before = {str(path): sha(path) for path in private.iterdir()}
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1',
               FONTCONFIG_FILE='/data/group_data/cx_group/tianshim/nb32_presentation_fonts/fonts.conf')
    command = [sys.executable, str(private/'build_story.py'), '--data', str(data),
               '--defense-data', str(defense_data), '--broad-data', str(broad_data), '--out', str(out)]
    result = subprocess.run(command, env=env, check=True, text=True, capture_output=True)
    (private/'build.stdout.txt').write_text(result.stdout)
    (private/'build.stderr.txt').write_text(result.stderr)
    if source_before != {str(path): sha(path) for path in source_paths()}:
        raise ValueError('Original dependency changed during rendering')
    if any(sha(path) != expected for path, expected in private_before.items()):
        raise ValueError('Private rendering source changed during execution')
    manifest = {
        'schema_version': 1,
        'scope': 'Visual palette only; no new data capture or scientific recalculation',
        'action_palette': ACTION_PALETTE, 'outcome_palette': OUTCOME_PALETTE,
        'text_contrast_ratios': ratios,
        'source_sha256': source_before, 'derived_source_sha256': private_before,
        'replacements': PATCHES, 'original_sources_unchanged': True,
        'build_manifest': {'path': str(out/'build_manifest.json'), 'sha256': sha(out/'build_manifest.json')},
        'inputs': {name: {'path': str(root/filename), 'sha256': sha(root/filename)}
                   for name, root, filename in [('post_obstruction', data, 'snapshot_manifest.json'),
                                               ('defense', defense_data, 'manifest.json'),
                                               ('whole_and_density', broad_data, 'manifest.json')]},
        'actual_pdf_visual_review': 'Pending separate real LibreOffice rendering and inspection',
    }
    (out/'palette_manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    print(result.stdout.strip())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for name in ('data', 'defense-data', 'broad-data', 'out'):
        parser.add_argument('--'+name, required=True, type=Path)
    args = parser.parse_args()
    render(args.data.resolve(), args.defense_data.resolve(), args.broad_data.resolve(), args.out.resolve())
