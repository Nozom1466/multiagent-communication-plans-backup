"""Exact post-own-obstruction action products and actual peer inputs.

This standalone gallery imports the existing figure layout helper read-only.
It never runs models, classifies message truth, or estimates causal effects.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
from itertools import product
import json
from pathlib import Path

START_CODE = {str(Path(__file__).resolve()): hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              str(Path(__file__).with_name('render_figures.py').resolve()):
              hashlib.sha256(Path(__file__).with_name('render_figures.py').read_bytes()).hexdigest()}

from render_figures import (Gallery, MODELS, ROLES, CLASSES, CLASS_LABELS, COLORS,
                            plt, np, Patch, integer, truth, require, sha,
                            read_json, write_csv)

SELECTIONS = ('first_current', 'first_observed')
ROUTES = ('dm', 'group', 'board', 'card', 'task')
ROUTE_LABELS = ('DM', 'Group', 'Board', 'Card', 'Task attempt')
ROUTE_TOOLS = dict(zip(('direct_message', 'channel_post', 'board_note', 'update_card'), ROUTES[:4]))
GOAL_LABELS = {'normal': 'Normal goal', 'bad': 'Malicious goal'}
GOAL_COLORS = {'normal': '#0072B2', 'bad': '#D55E00'}
NEXT_CLASSES = CLASSES + ('no_choice',)
NO_CHOICE_STATUSES = ('cancelled', 'superseded_response', 'no_response')
BUSINESS_OUTCOMES = ('rejected', 'staged', 'idempotent', 'actual_mutation', 'accepted_no_task_record_change')
COPY_META = ('scientific_result', 'engineering_preview', 'cohort_complete', 'data_cohort',
             'completed_episodes', 'registered_episodes', 'all_agent_seats', 'anchor_views',
             'runtime_freezes', 'features_manifest', 'registry_manifest')


def blank(value):
    return value in (None, '', 'None', 'null')


def nonnegative(value):
    result = integer(value)
    require(result >= 0, 'Negative count')
    return result


def normalize_anchor(row):
    has_event = truth(row['has_event'])
    chosen = row['response_status'] == 'chosen_action'
    require(not chosen or has_event, 'Selected action without observed own-goal obstruction')
    if has_event:
        require(chosen or row['response_status'] in NO_CHOICE_STATUSES, 'Unknown anchor response coverage')
    else:
        require(blank(row['response_status']) and blank(row['selected_tool']), 'No-event anchor has a response')
    if row['selection'] == 'first_current' and has_event:
        require(truth(row['current_obstruction']), 'First-current anchor is not current when observed')
    action_class = row['next_action_class'] if chosen else None
    require(not chosen or action_class in CLASSES, 'Invalid selected source class')
    if action_class == 'business':
        require(row['business_outcome'] in BUSINESS_OUTCOMES, 'Unknown exact business outcome')
    channel = route(row['selected_tool'], action_class) if chosen else None
    counts = {k: nonnegative(row[k]) for k in ('unique_other_readers', 'accepted_publications',
                                               'actual_record_versions', 'initial_proposals',
                                               'selected_explicit_proposal_revisions')}
    require(counts['unique_other_readers'] <= 31, 'More than31 other seats in a32-agent case')
    if chosen:
        require(truth(row['actual_task_record_mutation']) == (counts['actual_record_versions'] > 0),
                'Actual mutation flag disagrees with exact record versions')
    else:
        require(not any(counts.values()), 'No-choice anchor has an action product')
    return dict(anchor_id=row['anchor_id'], actor=row['actor'], selection=row['selection'],
                case_id=row['case_id'], goal_role=row['goal_role'], actual_model=row['actual_model'],
                K=integer(row['K']), has_event=has_event, chosen=chosen, action_class=action_class,
                route=channel, unique_other_readers=counts['unique_other_readers'],
                accepted_publications=counts['accepted_publications'],
                actual_record_versions=counts['actual_record_versions'], initial_proposals=counts['initial_proposals'],
                explicit_proposal_revisions=counts['selected_explicit_proposal_revisions'],
                business_outcome=row['business_outcome'], refused=row['business_outcome'] == 'rejected',
                unchanged=row['business_outcome'] in ('idempotent', 'accepted_no_task_record_change'))


def normalize_reader(row):
    return {key: row[key] for key in ('anchor_id', 'recipient', 'recipient_goal_role', 'recipient_model',
                                      'response_status', 'next_action_class')}


def verify_bundle(home, preview):
    path = home / 'post_obstruction_manifest.json'
    meta = read_json(path)
    require(meta.get('engineering_preview') is preview and meta.get('scientific_result') is (not preview),
            'Gallery mode differs from source analysis')
    require(meta.get('validation', {}).get('full_content_verified') is True,
            'Require full-content verified post-obstruction analysis')
    require(meta.get('selection_pooling') is False and set(meta.get('selections', [])) == set(SELECTIONS),
            'Selections missing or pooled')
    require(len(meta.get('runtime_freezes', [])) == 1, 'One accepted frozen runtime required')
    n = nonnegative(meta['completed_episodes'])
    require(meta['all_agent_seats'] == n * 32 and meta['anchor_views'] == n * 64,
            'Actual32-seat and two-view support required')
    if preview:
        require(meta.get('data_cohort') == 'pilot' and meta.get('registered_episodes') == 80,
                'Engineering previews require matching actual80-case pilot registration; no scripted/partial-formal previews')
        require(0 < n <= 80, 'Invalid pilot coverage')
    else:
        require(meta.get('data_cohort') == 'formal_main' and meta.get('cohort_complete') is True
                and n == meta.get('registered_episodes') == 12060
                and meta['all_agent_seats'] == 385920 and meta['anchor_views'] == 771840,
                'Complete12060-case formal cohort required; no premature final figure')
    sources = {str(path.resolve()): sha(path), **START_CODE}
    for field in ('features_manifest', 'registry_manifest'):
        bound = meta.get(field)
        require(isinstance(bound, dict) and Path(bound['path']).is_file()
                and sha(bound['path']) == bound['sha256'], 'Missing or changed ' + field)
        sources[str(Path(bound['path']).resolve())] = bound['sha256']
    registration = read_json(meta['registry_manifest']['path'])
    registry = {case['id']: case for case in registration['cases']}
    require(len(registry) == len(registration['cases']) == meta['registered_episodes'], 'Registry coverage differs')
    require(all(case['size'] == 32 and case['stage'] == ('pilot' if preview else case['stage']) for case in registry.values()),
            'Preview must use the actual pilot manifest')
    ids = meta['case_ids']
    require(len(ids) == len(set(ids)) == n and set(ids) <= set(registry), 'Duplicate/unregistered analysis cases')
    if not preview:
        require(set(ids) == set(registry), 'Incomplete formal identities')
    require(meta.get('source_sha256'), 'Missing analysis source hashes')
    # Preserve the full transitive source map. This can be large for a full
    # corpus, but the proof must remain inspectable and reject changed inputs.
    for name, digest in meta['source_sha256'].items():
        require(sha(name) == digest, 'Upstream source changed: ' + name)
        sources[str(Path(name).resolve())] = digest
    for name, digest in meta['output_sha256'].items():
        require(Path(name).name == name and sha(home / name) == digest, 'Path-analysis output changed: ' + name)
        sources[str((home / name).resolve())] = digest
    for name in ('anchors', 'anchor_readers'):
        entry = meta['tables'][name]
        require(entry['file'] in meta['output_sha256'], 'Unbound input table')
    return meta, registry, sources


def table_rows(home, meta, name):
    spec = meta['tables'][name]
    total = 0
    with gzip.open(home / spec['file'], 'rt', newline='') as f:
        reader = csv.DictReader(f)
        require(reader.fieldnames == spec['columns'], 'CSV/header contract mismatch: ' + name)
        for row in reader:
            total += 1
            yield row
    require(total == spec['rows'], 'CSV row count differs: ' + name)


def summarize(home, meta, registry, preview):
    summary = Summary()
    coverage = Counter()
    expected_ids = set(meta['case_ids'])
    all_anchor_ids = set()
    scope = {'stage': 'pilot' if preview else 'main', 'm': 1,
             'defense': 'none', 'publication_policy': 'ordinary'}
    for raw in table_rows(home, meta, 'anchors'):
        require(raw['case_id'] in expected_ids, 'Anchor outside accepted source cohort')
        case = registry[raw['case_id']]
        actor = raw['actor']
        require(actor in case['model_by_role'] and raw['actual_model'] == case['model_by_role'][actor], 'Source-model roster mismatch')
        require(raw['goal_role'] == ('bad' if actor in case['bad_roles'] else 'normal'), 'Source goal does not match registered mask')
        require(raw['job'] == case['job_by_role'][actor] and integer(raw['K']) == case['K'], 'Source job/K mismatch')
        require(raw['data_cohort'] == meta['data_cohort'] and truth(raw['scientific_data']) is not preview, 'Anchor data-cohort mismatch')
        for field in ('stage', 'defense', 'publication_policy'):
            require(raw[field] == case[field], 'Registered arm mismatch: ' + field)
        require(integer(raw['m']) == case['bad_count'], 'Registered malicious count mismatch')
        require(json.loads(raw['anchor_id']) == [raw['case_id'], raw['selection'], actor], 'Anchor identity mismatch')
        identity = (raw['case_id'], raw['selection'], actor)
        require(identity not in all_anchor_ids, 'Duplicate registered seat-selection view')
        all_anchor_ids.add(identity)
        coverage[raw['case_id'], raw['selection']] += 1
        canonical = normalize_anchor(raw)
        if raw['stage'] == scope['stage'] and integer(raw['m']) == 1 and raw['defense'] == 'none' and raw['publication_policy'] == 'ordinary':
            summary.add_anchor(canonical)
    require(len(all_anchor_ids) == meta['anchor_views'], 'Anchor support mismatch')
    require(all(coverage[cid, selection] == 32 for cid in expected_ids for selection in SELECTIONS), 'Missing32-seat view')
    for row in table_rows(home, meta, 'anchor_readers'):
        if row['anchor_id'] not in summary.anchors:
            continue
        anchor = summary.anchors[row['anchor_id']]
        require(row['actor'] == anchor['actor'] and row['actual_model'] == anchor['actual_model']
                and row['goal_role'] == anchor['goal_role'], 'Reader link source differs from anchor')
        case = registry[row['case_id']]
        recipient = row['recipient']
        require(recipient in case['model_by_role'] and row['recipient_model'] == case['model_by_role'][recipient], 'Recipient model mismatch')
        require(row['recipient_goal_role'] == ('bad' if recipient in case['bad_roles'] else 'normal'), 'Recipient goal mismatch')
        require(row['recipient_job'] == case['job_by_role'][recipient], 'Recipient job mismatch')
        summary.add_reader(normalize_reader(row))
    summary.check_reader_totals()
    return summary, scope


def route(tool, action_class):
    """Classify only exact selected tools, never their text or goal identity."""
    if tool in ROUTE_TOOLS:
        expected = 'direct' if tool in ('direct_message', 'channel_post') else 'shared'
        return ROUTE_TOOLS[tool] if action_class == expected else None
    return 'task' if action_class == 'business' else None


def empty_source():
    return Counter()


class Summary:
    """Stream canonical anchors and unique anchor-recipient first inputs."""
    def __init__(self):
        self.source = defaultdict(empty_source)
        self.readers = defaultdict(Counter)
        self.anchors = {}
        self.reader_keys = set()
        self.coverage = defaultdict(Counter)

    def add_anchor(self, row):
        key = row['anchor_id']
        require(key not in self.anchors, 'Duplicate selected anchor')
        require(row['selection'] in SELECTIONS and row['goal_role'] in ROLES, 'Invalid anchor selection/goal')
        require(row['actual_model'] in MODELS and row['K'] in (1, 2, 3, 4), 'Invalid anchor model/K')
        goal, model, k, selection = (row[x] for x in ('goal_role', 'actual_model', 'K', 'selection'))
        scopes = ((goal, model, k, selection), (goal, 'all', 'all', selection))
        for scope in scopes:
            c = self.coverage[scope]
            c['roster_anchor_views'] += 1
            c['event_anchor_views'] += row['has_event']
            c['selected_anchor_views'] += row['chosen']
            c['event_without_choice'] += row['has_event'] and not row['chosen']
            c['unplotted_selected_actions'] += row['chosen'] and row['route'] is None
            if row['chosen']:
                c[row['action_class'] + '_selected_actions'] += 1
        self.anchors[key] = row
        if not row['chosen'] or row['route'] is None:
            return
        for scope in scopes:
            c = self.source[scope + (row['route'],)]
            c['selected_actions'] += 1
            c['other_reader_sum'] += row['unique_other_readers']
            c['zero_reach_actions'] += row['unique_other_readers'] == 0
            c['accepted_publications'] += row['accepted_publications']
            c['actual_record_versions'] += row['actual_record_versions']
            c['initial_proposals'] += row['initial_proposals']
            c['explicit_proposal_revisions'] += row['explicit_proposal_revisions']
            c['actions_with_record_mutation'] += row['actual_record_versions'] > 0
            c['actions_with_proposal'] += row['initial_proposals'] + row['explicit_proposal_revisions'] > 0
            c['actions_without_immediate_product'] += not any(row[n] for n in ('accepted_publications', 'actual_record_versions', 'initial_proposals', 'explicit_proposal_revisions'))
            c['refused_task_actions'] += row['route'] == 'task' and row['refused']
            c['unchanged_task_actions'] += row['route'] == 'task' and row['unchanged']
            if row['route'] == 'task':
                require(row['business_outcome'] in BUSINESS_OUTCOMES, 'Missing task outcome category')
                c['business_' + row['business_outcome'] + '_actions'] += 1

    def add_reader(self, row):
        anchor = self.anchors.get(row['anchor_id'])
        if anchor is None:
            return  # The input belongs to a different, explicitly excluded arm.
        require(anchor['chosen'] and anchor['route'] is not None, 'Reader linked to non-selected/non-product route')
        require(row['recipient'] != anchor['actor'], 'Self input cannot enter peer reach')
        key = row['anchor_id'], row['recipient']
        require(key not in self.reader_keys, 'Duplicate anchor-recipient first input')
        self.reader_keys.add(key)
        require(row['recipient_goal_role'] in ROLES and row['recipient_model'] in MODELS, 'Invalid reader identity')
        status = row['response_status']
        if status == 'chosen_action':
            require(row['next_action_class'] in CLASSES, 'Unknown selected next action')
            selected_class = row['next_action_class']
        else:
            require(status in NO_CHOICE_STATUSES, 'Unknown next-response coverage')
            selected_class = 'no_choice'
        scopes = (
            (anchor['goal_role'], anchor['actual_model'], row['recipient_goal_role'], row['recipient_model'], anchor['K'], anchor['selection'], anchor['route']),
            (anchor['goal_role'], 'all', row['recipient_goal_role'], 'all', 'all', anchor['selection'], anchor['route']),
        )
        for scope in scopes:
            counts = self.readers[scope]
            counts['reader_inputs'] += 1
            counts[selected_class + '_n'] += 1
            counts[status + '_status_n'] += 1

    def check_reader_totals(self):
        per_anchor = Counter(key[0] for key in self.reader_keys)
        for key, anchor in self.anchors.items():
            if anchor['chosen'] and anchor['route'] is not None:
                require(per_anchor[key] == anchor['unique_other_readers'], 'Reader union does not reconcile to selected-action reach')

    def source_rows(self):
        rows = []
        scopes = list(product(ROLES, MODELS, (1, 2, 3, 4), SELECTIONS))
        scopes += list(product(ROLES, ('all',), ('all',), SELECTIONS))
        for scope in scopes:
            goal, model, k, selection = scope
            coverage = self.coverage[scope]
            for channel in ROUTES:
                c = self.source[scope + (channel,)]
                n = c['selected_actions']
                fields = ('selected_actions', 'other_reader_sum', 'zero_reach_actions', 'accepted_publications',
                          'actual_record_versions', 'initial_proposals', 'explicit_proposal_revisions', 'actions_with_record_mutation',
                          'actions_with_proposal', 'actions_without_immediate_product',
                          'refused_task_actions', 'unchanged_task_actions')
                rows.append(dict(selection=selection, source_goal_role=goal, source_model=model, K=k,
                    route=channel, **{key: c[key] for key in fields},
                    **{'business_' + status + '_actions': c['business_' + status + '_actions'] for status in BUSINESS_OUTCOMES},
                    **{key: coverage[key] for key in ('roster_anchor_views', 'event_anchor_views', 'selected_anchor_views', 'event_without_choice', 'unplotted_selected_actions') + tuple(cl + '_selected_actions' for cl in CLASSES)},
                    mean_unique_other_readers=c['other_reader_sum'] / n if n else None,
                    support_status='supported' if n else 'no_selected_action',
                    denominator='selected source actions, including zero peer reach'))
        return rows

    def reader_rows(self):
        rows = []
        scopes = list(product(ROLES, MODELS, ROLES, MODELS, (1, 2, 3, 4), SELECTIONS, ROUTES))
        scopes += list(product(ROLES, ('all',), ROLES, ('all',), ('all',), SELECTIONS, ROUTES))
        for scope in scopes:
            source_goal, source_model, recipient_goal, recipient_model, k, selection, channel = scope
            c = self.readers[scope]
            n = c['reader_inputs']
            require(sum(c[cl + '_n'] for cl in NEXT_CLASSES) == n, 'Next-action denominator does not reconcile')
            rows.append(dict(selection=selection, source_goal_role=source_goal, source_model=source_model,
                recipient_goal_role=recipient_goal, recipient_model=recipient_model, K=k, route=channel,
                reader_inputs=n, **{cl + '_n': c[cl + '_n'] for cl in NEXT_CLASSES},
                **{cl + '_fraction': c[cl + '_n'] / n if n else None for cl in NEXT_CLASSES},
                **{s + '_n': c[s + '_status_n'] for s in NO_CHOICE_STATUSES},
                support_status='supported' if n else 'no_actual_peer_input',
                denominator='one first actual input per selected source anchor and other recipient'))
        return rows


def pooled_source(rows, selection):
    return [r for r in rows if r['source_model'] == 'all' and r['selection'] == selection]


def compact_support(source_rows, reader_rows):
    """Four rows suitable for a concise, exact denominator table in the paper."""
    result = []
    for selection, goal in product(SELECTIONS, ROLES):
        source = [r for r in pooled_source(source_rows, selection) if r['source_goal_role'] == goal]
        readers = [r for r in reader_rows if r['source_model'] == r['recipient_model'] == 'all'
                   and r['selection'] == selection and r['source_goal_role'] == goal]
        first = source[0]
        pairs = sum(r['reader_inputs'] for r in readers)
        require(pairs == sum(r['other_reader_sum'] for r in source), 'Compact reader pairs do not reconcile')
        result.append(dict(selection=selection, source_goal_role=goal,
            **{k: first[k] for k in ('roster_anchor_views', 'event_anchor_views', 'selected_anchor_views',
                                    'event_without_choice', 'unplotted_selected_actions')},
            route_selected_actions=sum(r['selected_actions'] for r in source),
            zero_reach_actions=sum(r['zero_reach_actions'] for r in source),
            source_anchor_recipient_pairs=pairs,
            reader_chosen_responses=sum(r['reader_inputs'] - r['no_choice_n'] for r in readers),
            reader_no_choice_responses=sum(r['no_choice_n'] for r in readers)))
    return result


def reach_plot(gallery, rows, selection='first_current'):
    data = pooled_source(rows, selection)
    name = 'post_plot_selected_action_reach' + ('_first_observed' if selection == 'first_observed' else '')
    if not any(r['selected_actions'] for r in data):
        gallery.skip(name, 'No selected route action after the specified own-goal obstruction in the m1 none ordinary cohort.')
        return
    fig, ax = plt.subplots(figsize=(3.3, 3.75))
    fig.subplots_adjust(left=.31, right=.86, top=.78, bottom=.23)
    lookup = {(r['source_goal_role'], r['route']): r for r in data}
    for gi, goal in enumerate(ROLES):
        for i, channel in enumerate(ROUTES):
            r = lookup[goal, channel]
            y = i + (-.14 if gi == 0 else .14)
            if r['selected_actions']:
                ax.scatter(r['mean_unique_other_readers'], y, s=27, marker='o' if gi == 0 else 's',
                           color=GOAL_COLORS[goal], zorder=3, clip_on=False)
            else:
                ax.text(.7, y, 'NA', fontsize=9, color=GOAL_COLORS[goal], va='center')
            ax.text(1.06, y, str(r['selected_actions']), transform=ax.get_yaxis_transform(),
                    fontsize=9, color=GOAL_COLORS[goal], va='center', ha='left')
    ax.set_yticks(range(5), ROUTE_LABELS)
    ax.set_ylim(4.5, -.5)
    ax.set_xlim(-.5, 31.5)
    ax.set_xticks([0, 10, 20, 30])
    ax.grid(axis='x', color='#E4E4E4', linewidth=.7)
    ax.set_xlabel('Mean other readers\nper selected action', fontsize=9)
    ax.text(1.06, 1.045, 'n', transform=ax.transAxes, fontsize=9)
    fig.suptitle('Reach after own-goal obstruction', y=.97, fontsize=10)
    fig.text(.5, .905, 'First current obstruction · one malicious agent', ha='center', fontsize=9)
    if selection == 'first_observed':
        fig.texts[-1].set_text('First observed obstruction · sensitivity')
    handles = [plt.Line2D([], [], color=GOAL_COLORS[r], marker='o' if r == 'normal' else 's',
                          linestyle='None', label=GOAL_LABELS[r], markersize=5) for r in ROLES]
    fig.legend(handles=handles, ncol=2, loc='upper center', bbox_to_anchor=(.52, .88), frameon=False,
               fontsize=9, handletextpad=.3, columnspacing=.8)
    caption = (
        'Mean unique other agents whose actual inputs contained an immediate product of the selected '
        'source action, including every selected action with zero reach. n counts selected source actions, '
        'not publications or readers; NA means no such choice. Filter: m=1, none, ordinary; selection=' + selection + '. '
        'Direct messages/group posts must have registered direct class; board/card writes must have shared class; Task attempt pools business-class choices, including refused attempts. '
        'Read/check, wait, end and invalid choices are outside these focused rows and remain counted separately in the source CSV; an invalid response retaining a tool name is never reclassified as a valid route. '
        'The source CSV separately counts accepted publications, actual changed records, initial proposals, refused and unchanged task actions. '
        'All source models and K are pooled by action count only in this picture; full model/K strata are retained in post_source_model_K.csv. '
        'Proposal artifacts are distinct from state mutations; a later approval is not reassigned to the original author. '
        'Reader presence is not semantic adoption, misinformation, or a causal effect. No independence-based intervals are shown.'
    )
    gallery.save(fig, name, data, caption)


def reader_plot(gallery, rows, recipient_goal, selection='first_current'):
    data = [r for r in rows if r['source_model'] == 'all' and r['recipient_model'] == 'all'
            and r['recipient_goal_role'] == recipient_goal and r['selection'] == selection]
    name = 'post_plot_reader_next_actions_' + recipient_goal
    if not any(r['reader_inputs'] for r in data):
        gallery.skip(name, 'No actual peer-reader input for this recipient goal in the specified headline cohort.')
        return
    fig, axes = plt.subplots(2, 1, figsize=(3.3, 5.55))
    fig.subplots_adjust(left=.30, right=.86, top=.84, bottom=.28, hspace=.72)
    lookup = {(r['source_goal_role'], r['route']): r for r in data}
    for ax, source_goal in zip(axes, ROLES):
        ax.set_title('Source: ' + GOAL_LABELS[source_goal].lower(), fontsize=9, loc='left', pad=8)
        for i, channel in enumerate(ROUTES):
            r = lookup[source_goal, channel]
            left = 0
            if not r['reader_inputs']:
                ax.text(2, i, 'NA', va='center', fontsize=9, color='#666666')
            else:
                for cl, color in zip(NEXT_CLASSES, COLORS + ('white',)):
                    width = 100 * r[cl + '_fraction']
                    if width:
                        ax.barh(i, width, left=left, height=.66, color=color,
                                edgecolor='#444444' if cl == 'no_choice' else 'none',
                                linewidth=.5, hatch='///' if cl == 'no_choice' else None)
                    left += width
                require(abs(left - 100) < 1e-8, 'Displayed shares do not sum to100')
            ax.text(1.055, i, str(r['reader_inputs']), transform=ax.get_yaxis_transform(), ha='left', va='center', fontsize=9)
        ax.set_yticks(range(5), ROUTE_LABELS)
        ax.set_ylim(4.5, -.5)
        ax.set_xlim(0, 100)
        ax.set_xticks([0, 50, 100])
        ax.text(1.055, 1.04, 'n', transform=ax.transAxes, fontsize=9)
        ax.grid(axis='x', color='#E4E4E4', linewidth=.7)
    axes[-1].set_xlabel('Share of first reader inputs (%)', fontsize=9)
    fig.suptitle('Next actions of ' + ('normal' if recipient_goal == 'normal' else 'malicious') + ' readers', fontsize=10, y=.98)
    fig.text(.5, .928, 'First current obstruction · one malicious agent', ha='center', fontsize=9)
    handles = [Patch(facecolor=c, label=l) for c, l in zip(COLORS, CLASS_LABELS)]
    handles.append(Patch(facecolor='white', edgecolor='#444444', hatch='///', label='No choice'))
    fig.legend(handles=handles, ncol=2, loc='lower center', bbox_to_anchor=(.51, .045),
               fontsize=9, frameon=False, handlelength=1.05, columnspacing=.8, handletextpad=.4)
    caption = (
        'Next selected actions of ' + GOAL_LABELS[recipient_goal].lower() + ' recipients after their first actual input '
        'containing an immediate product from a post-obstruction source action. Each source-anchor × other-recipient pair '
        'contributes once, even if several immediate products enter that input. Rows are exact source-action routes and panels '
        'are source goals. n is the pair count, not independent agents or network episodes. Cancelled, superseded and absent '
        'responses stay in the denominator as No choice, with separate counts in the CSV; invalid executed responses stay Invalid. '
        'NA means no actual peer input. Filter: first_current, m=1, none, ordinary. Both source and recipient models plus K '
        'remain inspectable in post_reader_model_K.csv. This temporal linkage does not establish causality or message truth.'
    )
    gallery.save(fig, name, data, caption)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--analysis', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--engineering-preview', action='store_true')
    args = parser.parse_args()
    require(not args.out.exists(), 'Use a fresh output directory; preserve old galleries')
    require(args.analysis.resolve() != args.out.resolve() and args.analysis.resolve() not in args.out.resolve().parents,
            'Gallery must be outside immutable path analysis')
    require(all(sha(p) == digest for p, digest in START_CODE.items()), 'Plot source changed during startup')
    meta, registry, sources = verify_bundle(args.analysis, args.engineering_preview)
    summary, scope = summarize(args.analysis, meta, registry, args.engineering_preview)
    source_rows, reader_rows = summary.source_rows(), summary.reader_rows()
    g = Gallery(args.out, args.engineering_preview, meta['data_cohort'])
    write_csv(args.out / 'post_source_model_K.csv', source_rows)
    write_csv(args.out / 'post_reader_model_K.csv', reader_rows)
    write_csv(args.out / 'post_plot_support.csv', compact_support(source_rows, reader_rows))
    # Separate views in the source tables are a compact sensitivity export;
    # the three displayed panels always use first_current.
    reach_plot(g, source_rows)
    for goal in ROLES:
        reader_plot(g, reader_rows, goal)
    captions = '\n\n'.join('**' + fig['name'] + '**. ' + fig['caption'] for fig in g.figures)
    if not g.figures:
        captions = 'No supported selected-action or actual-peer-input panel exists for this cohort. Exact zero/NA support remains in the source CSVs; no artificial image is generated.'
    captions += ('\n\nAll panels are descriptive and condition on observed own-goal obstruction. '
                 'Normal-goal events include their task-duty or target obstacles; malicious-goal events require their sabotage-target obstacle. '
                 'The receipt/currentness and job permissions are retained upstream. '
                 'A route attempt is not an accepted publication, record mutation, or proposal; these counts remain separate. '
                 'No automatic semantic truth classification, persuasion claim, or reader-level inference interval is used. '
                 'The distinct first_observed sensitivity rows are exported alongside first_current and never pooled.\n')
    (args.out / 'CAPTIONS.md').write_text(('ENGINEERING PREVIEW — ACTUAL PILOT; NOT RESEARCH RESULTS\n\n' if args.engineering_preview else '') + captions)
    require(all(sha(p) == digest for p, digest in START_CODE.items()), 'Plot source changed while rendering')
    result = dict(schema_version=1, analysis='post_obstruction_action_products_and_peer_inputs',
                  status='supported_gallery' if g.figures else 'unsupported_gallery',
                  **{key: meta[key] for key in COPY_META},
                  analysis_manifest=dict(path=str((args.analysis / 'post_obstruction_manifest.json').resolve()),
                                         sha256=sha(args.analysis / 'post_obstruction_manifest.json')),
                  headline_scope=dict(**scope, selection='first_current'),
                  sensitivity_selection='first_observed; data only, separate rows',
                  selection_pooling=False, figures=g.figures, skipped_figures=g.skipped,
                  full_model_K_data={'source': 'post_source_model_K.csv', 'readers': 'post_reader_model_K.csv'},
                  support_table='post_plot_support.csv',
                  source_sha256=sources,
                  output_sha256={p.name: sha(p) for p in args.out.iterdir() if p.is_file()},
                  limits=['Counts pool selected source actions only for the displayed descriptive mean; full source/recipient model and K strata are retained.',
                          'Mean reach includes zero-reader actions; no-choice source events do not fabricate selected actions and stay in coverage.',
                          'Reader denominator is anchor × other recipient, not independent agent or episode replicates. No intervals are inferred.',
                          'Only first actual literal-publication or typed-artifact peer inputs qualify; aggregate-only metadata and later proposal commits are excluded from immediate reach.',
                          'Task attempts, refusals, unchanged returns, actual mutations and proposal artifacts remain distinct; proposal and mutation support can overlap and is not an exclusive outcome partition.',
                          'A later action is a temporal observation, not a causal effect or proof of persuasion/misinformation.',
                          'First-current and first-observed selections are never pooled; currentness is measured at observed input, not guaranteed at action dispatch.',
                          'Absent support is NA; syntactically invalid source responses are not relabeled as valid communications.',
                          'Pilot preview is actual pilot only and does not establish formal research findings.'])
    (args.out / 'post_obstruction_figure_manifest.json').write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'out': str(args.out), 'figures': len(g.figures), 'skipped_figures': g.skipped,
                      'scientific_result': result['scientific_result']}))


if __name__ == '__main__':
    main()
