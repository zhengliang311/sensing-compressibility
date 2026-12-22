"""New join contracts use only synthetic published daily statistics."""
import ast
import copy
from itertools import product
import json
import math
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import stage2_epa_l1_fault_join_20261126_r1 as w


def write(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, allow_nan=False)


def save_arrays(directory, values):
    artifacts = {}
    for name, value in values.items():
        with (directory / (name + '.npy')).open('xb') as stream:
            np.save(stream, value, allow_pickle=False)
        artifacts[name + '.npy'] = dict(shape=list(value.shape), dtype=str(value.dtype))
    return artifacts


def annual_counts(total):
    values = np.full(365, total // 365, dtype=np.int64)
    values[:total % 365] += 1
    return values


def fixture():
    """Full8800 nominal coverage with185 synthetic unique owners, not real data."""
    directory = ROOT / 'logs' / ('epa_l1_fault_join_synthetic_' + uuid.uuid4().hex)
    directory.mkdir()
    directories = {b: directory / b for b in w.BLOCKS}
    directories.update(normal=directory / 'normal', plan=directory / 'plan', accepted_l1_pilot=directory / 'pilot', joined=directory / 'joined')
    for d in directories.values():
        d.mkdir()
    counts = {v: annual_counts(n) for v, n in zip(w.VIEWS, (628980, 110248))}
    normal_values = dict(model_sse=np.full((365, 88), 2., dtype=np.float64),
        matched_reference_sse=np.full((365, 88), 4., dtype=np.float64),
        valid_count=np.ones((365, 88), dtype=np.int64), day_start_us=w.DAY.copy())
    normal_rows, normal_index = [], {}
    for k, m, v in product(w.BUDGETS, w.METHODS, w.VIEWS):
        col = len(normal_rows); normal_index[k, m, v] = col
        normal_rows.append([w.CASE, m, k, v, 'available', col])
        normal_values['valid_count'][:, col] = counts[v]
    normal_complete = dict(scheduler_task_id='t30919', future_read=False, ledger_rows=normal_rows,
        artifacts=save_arrays(directories['normal'], normal_values))
    write(directories['normal'] / 'complete.json', normal_complete)
    owners, ledger, parts, baseline = {}, [], {}, {}

    def coordinate(k, m, family, rep, percent):
        return '%s/k%04d/%s/p%d/%s' % (w.CASE, k, 'leverage' if family == 'leverage' else 'random%02d' % rep, percent, m)

    def owner(key, k, m, p, block):
        count = (k * p + 99) // 100
        # Arbitrary labels make different synthetic exact sets, never real sites.
        labels = list(range(1000 * len(owners), 1000 * len(owners) + count))
        obj = dict(owner_key=key, case=w.CASE, original_budget=k, method=m, failed_physical_ids=labels,
            failed_rows=labels, owner_block=block, source_directory=str(directories[block]), daily_columns=None)
        if block == 'accepted_l1_pilot':
            obj['original_task'] = 't38209'
            first = 2 * sum(v['owner_block'] == block for v in owners.values())
            obj['daily_columns'] = [first, first + 1]
        owners[key] = obj
        return key

    # The accepted pilot has the actual16-coordinate/32-column API.
    for family, k, m, p in product(w.FAMILIES, w.BUDGETS, w.METHODS, w.PERCENTS):
        rep = 0 if family == 'random' else None
        key = coordinate(k, m, family, rep, p)
        baseline[k, m, family, p] = owner(key, k, m, p, 'accepted_l1_pilot' if k == 63 else 'base')
    for index, block in enumerate(w.BLOCKS):
        start = 0 if block == 'base' else 1 + (index - 1) * 11
        reps = [0] if block == 'base' else list(range(start, min(start + 11, 99)))
        groups = [('random', rep) for rep in reps] + ([('leverage', None)] if block == 'base' else [])
        for family, rep in groups:
            for k, m, p in product(w.BUDGETS, w.METHODS, w.PERCENTS):
                key = coordinate(k, m, family, rep, p)
                own = baseline[k, m, family, p]
                if block != 'base' and (rep, k, m, p) == (start, 2, 'sample_lmmse', 5):
                    own = owner(key, k, m, p, block)
                failed = (k * p + 99) // 100
                ledger.append(dict(coordinate_key=key, case=w.CASE, original_budget=k, method=m,
                    family=family, replicate=rep, nominal_percent=p, failed_count=failed,
                    realized_fraction=failed/k, block=block, owner_key=own,
                    weight_numerator=1, weight_denominator=99 if family == 'random' else 1))
    targets, sources = [], {}
    for block in (*w.BLOCKS, 'accepted_l1_pilot'):
        own = [o for o in owners.values() if o['owner_block'] == block]
        rows = [r for r in ledger if r['block'] == block]
        parts[block] = dict(owner_keys=[o['owner_key'] for o in own], nominal_coordinates=len(rows),
            new_owner_coordinates=len(own), referenced_owner_blocks=sorted({owners[r['owner_key']]['owner_block'] for r in rows}))
        columns, records, value_cols = [], [], []
        for serial, o in enumerate(own):
            first = len(columns); o['daily_columns'] = [first, first + 1] if block == 'accepted_l1_pilot' else None
            totals = {}
            diagnostics = dict(maximum_normalized_backward_error=1e-16, maximum_conservative_forward_error_bound=1e-12) if o['method'] == 'sample_lmmse' else dict(maximum_solve_backward_error=1e-15)
            for j, view in enumerate(w.VIEWS):
                # Old base and pilot errors2; every later block unique owner4.
                mse = 2. if block in ('base', 'accepted_l1_pilot') else 4.
                col = len(columns); ncol = normal_index[o['original_budget'], o['method'], view]
                column = dict(column=col, owner_key=o['owner_key'], case=w.CASE, original_budget=o['original_budget'], method=o['method'], view=view, normal_daily_column=ncol)
                if block == 'accepted_l1_pilot':
                    column.update(scenario='synthetic-pilot-' + str(serial), failed_count=len(o['failed_rows']))
                columns.append(column)
                model = counts[view].astype(np.float64) * mse
                reference = counts[view].astype(np.float64) * 5.
                value_cols.append(dict(model_sse=model, matched_reference_sse=reference, valid_count=counts[view],
                    fault_minus_normal_sse=model-normal_values['model_sse'][:, ncol]))
                n = int(counts[view].sum()); a, b = float(model.sum()), float(reference.sum())
                totals[view] = dict(valid_count=n, model_sse=a, matched_reference_sse=b, rmse_original=math.sqrt(a/n),
                    matched_gain_MSE=(b-a)/n, prediction_coverage=1.)
            records.append(dict(owner_key=o['owner_key'], original_budget=o['original_budget'], method=o['method'],
                failed_count=len(o['failed_rows']), daily_columns=[first, first+1], totals=totals, diagnostics=diagnostics))
        values = {name: np.column_stack([v[name] for v in value_cols]) for name in w.ARRAY_NAMES[:-1]}
        values['day_start_us'] = w.DAY.copy()
        compact = []
        for k, m in product(w.BUDGETS, w.METHODS):
            rr = [r for r in records if (r['original_budget'], r['method']) == (k, m)]
            if rr:
                vv = {v: dict(valid_count_values=sorted({r['totals'][v]['valid_count'] for r in rr}),
                    minimum_model_rmse=min(r['totals'][v]['rmse_original'] for r in rr),
                    maximum_model_rmse=max(r['totals'][v]['rmse_original'] for r in rr)) for v in w.VIEWS}
                compact.append(dict(original_budget=k, method=m, computed_owners=len(rr), views=vv, numerical_maxima=rr[0]['diagnostics']))
        own_keys = {o['owner_key'] for o in own}
        complete = dict(scheduler_task_id='t38209' if block == 'accepted_l1_pilot' else w.TASKS[w.BLOCKS.index(block)],
            future_read=False, nominal_fault_coordinates=len(rows), computed_owner_coordinates=len(own), daily_columns=len(columns),
            within_block_alias_coordinates=sum(r['owner_key'] != r['coordinate_key'] and r['owner_key'] in own_keys for r in rows),
            external_alias_coordinates=sum(owners[r['owner_key']]['owner_block'] != block for r in rows),
            referenced_owner_blocks=parts[block]['referenced_owner_blocks'], original_random_weights_preserved=True,
            artifacts=save_arrays(directories[block], values), by_budget_method=compact)
        write(directories[block] / 'columns.json', columns); write(directories[block] / 'complete.json', complete)
        write(directories[block] / 'owner_records.json', records)
        write(directories[block] / 'block_manifest.json', dict(block=block, owner_plan_task='t38233', future_read=False,
            owners=own, nominal_ledger=rows, external_owner_references={r['owner_key']: owners[r['owner_key']] for r in rows if owners[r['owner_key']]['owner_block'] != block}))
        if block != 'accepted_l1_pilot':
            targets.append(dict(block=block, task_id=complete['scheduler_task_id'], output=str(directories[block]), expected=complete))
        sources[block] = dict(directory=str(directories[block]), columns=columns,
            owner_columns={o['owner_key']: [2*i, 2*i+1] for i, o in enumerate(own)}, arrays=values)
    del parts['accepted_l1_pilot']
    plan = dict(future_read=False, owners=owners, ledger=ledger, blocks=parts, all_random_replicates_retained=99)
    # Files must reflect final pilot columns, but old/new manifests use separate
    # own lists and are already correct (new owners retain daily_columns=None).
    write(directories['plan'] / 'owner_plan.json', plan)
    write(directories['plan'] / 'complete.json', dict(scheduler_task_id='t38233', nominal_fault_coordinates=8800, validation_payload_read=False))
    layout = dict(plan=str(directories['plan']), normal=str(directories['normal']), pilot=str(directories['accepted_l1_pilot']), targets=targets)
    expected = dict(nominal=8800, unique=len(owners), aliases=8800-len(owners), pilot=16, new=len(owners)-16)
    return directory, layout, plan, sources, normal_values, normal_index, expected


class JoinContracts(unittest.TestCase):
    def test_original_pure_helper_unchanged_and_actual_input_contract(self):
        original = ast.parse((ROOT/'scripts/revision/verify_stage2_epa_l1_first_three_stored_once_20261125_r2.py').read_text(encoding='utf-8'))
        extracted = ast.parse((ROOT/'scripts/revision'/ (w.HELPER+'.py')).read_text(encoding='utf-8'))
        old = next(n for n in original.body if isinstance(n, ast.FunctionDef) and n.name == 'verify_stored')
        new = next(n for n in extracted.body if isinstance(n, ast.FunctionDef) and n.name == 'verify_stored')
        self.assertEqual(ast.dump(old, include_attributes=False), ast.dump(new, include_attributes=False))
        self.assertEqual(json.loads((ROOT/'configs'/ (w.NAME+'.json')).read_text()), w.definition())
        self.assertTrue(all(r['max_bytes'] > 0 for r in w.source_inputs().values()))
        self.assertFalse(any('validation_pm25.npy' in r['path'] or 'predictions' in r['path'] or 'future' in r['path'] for r in w.source_inputs().values()))
        self.assertEqual([t['block'] for t in w.input_layout()['targets'] if t['block'] in w.NEW_BLOCKS], list(w.NEW_BLOCKS))

    def test_full_worker_to_original_helper_join_with99_nominal_weights_and_small_publication(self):
        folder, layout, plan, sources, normal, mapping, expected = fixture()
        helper = w.modules()['stored']; observed = []
        verify = helper.verify_stored
        def actual_verify(spec):
            observed.append([t['block'] for t in spec['targets']])
            return verify(spec)
        resource = SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _: SimpleNamespace(ru_maxrss=1234))
        with patch.object(helper, 'verify_stored', side_effect=actual_verify), patch.object(w, 'EXPECTED', expected), \
                patch.dict(sys.modules, resource=resource):
            report = w.run(task='tSynthetic', node='node001', math_modules={'stored': helper}, runtime={}, directory=folder/'joined', layout=layout)
        self.assertEqual(observed, [list(w.NEW_BLOCKS)])
        self.assertEqual((len(report['descriptive_rows']),report['fault_summary_coordinates'],report['combined_condition_coordinates']), (176,352,396))
        self.assertLessEqual((folder/'joined/complete.json').stat().st_size, 32768)
        self.assertEqual(len(json.loads((folder/'joined/nominal_owner_join.json').read_text())['nominal_coordinates']),8800)
        target = next(r for r in report['descriptive_rows'] if r[:4] == [2,0,0,5])
        # Nine distinct later owners each appear once. All other90 nominal
        # scenarios reuse the baseline: owner-equal weighting would give3.8.
        self.assertAlmostEqual(target[5]**2, (90*2+9*4)/99)
        self.assertNotAlmostEqual(target[5]**2, 3.8)
        self.assertFalse(report['accepted_three_blocks_revalidated'])
        self.assertFalse(report['normal_arrays_republished'])
        self.assertFalse(report['future_read'])
        self.assertFalse(report['formal_inference_or_selection'])

    def test_join_rejects_wrong99_weight_cross_budget_alias_and_new_stored_count(self):
        folder, layout, plan, sources, normal, mapping, expected = fixture()
        with patch.object(w, 'EXPECTED', expected):
            bad = copy.deepcopy(plan); bad['ledger'][0]['weight_denominator'] = 98
            with self.assertRaisesRegex(ValueError,'random weight'): w.bind_nominal_owners(bad,sources)
            bad = copy.deepcopy(plan); row = bad['ledger'][0]
            row['owner_key'] = next(k for k,v in bad['owners'].items() if v['original_budget'] != row['original_budget'])
            with self.assertRaisesRegex(ValueError,'cross-budget'): w.bind_nominal_owners(bad,sources)
        target = next(t for t in layout['targets'] if t['block'] == w.NEW_BLOCKS[0])
        path = Path(target['output'])/'valid_count.npy'
        changed = np.load(path, allow_pickle=False); changed[0,0] += 1
        with path.open('wb') as stream: np.save(stream,changed,allow_pickle=False)
        with self.assertRaisesRegex(ValueError,'daily valid count'):
            w.modules()['stored'].verify_stored(dict(plan=layout['plan'],normal=layout['normal'],targets=[target]))


if __name__ == '__main__':
    unittest.main()
