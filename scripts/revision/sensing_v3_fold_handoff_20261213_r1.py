"""Two separate V3 phases. Fit with non-target summaries, then score a saved pair of views."""
from __future__ import annotations

import json
from math import isclose
from pathlib import PurePosixPath
from statistics import fmean

import sensing_v3_fold_predict_20261213_r1 as predict
import sensing_v3_fold_score_20261213_r1 as score
from sensing_v3_response_read_20261213_r1 import SOURCES, extract_case


def response_paths(plan, panel, family, phase):
    """Per-phase input list, never a combined folder of training and evaluation labels."""
    train, held = predict.split_cases(family, panel)
    selected = {'predict':train, 'evaluate':held}[phase]
    result = {}
    for case in selected:
        s, = [v for v in plan['cases'] if v['case_id'] == case]
        tasks = [f['scheduler_task_id'] for f in s['files']]
        if tuple(tasks) != SOURCES[case].tasks:
            raise ValueError('not the accepted response task set')
        result[case] = {task:str(PurePosixPath(plan['data_root'], f['remote_directory'], 'complete.json'))
                        for task, f in zip(tasks,s['files'])}
    return result


def _coverage(plan, panel, family, phase, inputs, features):
    expected = response_paths(plan, panel, family, phase)
    if set(inputs)!=set(expected) or any(set(inputs[k])!=set(expected[k]) for k in expected):
        raise ValueError('wrong side of holdout, unpaired case or wrong source shard')
    train, held = predict.split_cases(family, panel)
    if set(features)!=set(train+held) or any(set(x)!=set(predict.FEATURE_KEYS) for x in features.values()):
        raise ValueError('incomplete panel or non-training field')
    cases = {}
    for case in train+held:
        row, = [v for v in plan['cases'] if v['case_id']==case]
        grid = predict.GRID[case]
        common = tuple(row['full_budgets'][i] for i in row['common_indices_0based'])
        if (row['holdout_family']!=grid.family or row['unit']!=features[case]['unit']
                or common!=grid.common or len(row['full_budgets'])!=grid.full_grid_n):
            raise ValueError('expected the original case-specific coverage and units')
        cases[case]=row
    return cases


def predict_pair(plan, features, training_reports, *, panel, family):
    """Supply only the small training reports for this fold. Both views precede scoring."""
    cases = _coverage(plan,panel,family,'predict',training_reports,features)
    train, held = predict.split_cases(family, panel)
    grids = {k:cases[k]['full_budgets'] for k in held}
    forecasts = {}
    for view in predict.VIEWS:
        observed = {k:extract_case(plan,k,training_reports[k],view,common_only=True) for k in train}
        forecasts[view] = predict.predict_fold(holdout_family=family, view=view, panel=panel,
                                             features=features, training_rmse=observed, target_budgets=grids)
    return dict(panel=panel, holdout_family=family, views=forecasts, training_tasks={k:list(SOURCES[k].tasks) for k in train})


def evaluate_pair(plan, features, saved_prediction_bytes, target_reports, *, panel, family):
    """Input is a previously serialized prediction, not a live fitted object or refit."""
    cases = _coverage(plan,panel,family,'evaluate',target_reports,features)
    train, held = predict.split_cases(family, panel)
    saved = json.loads(saved_prediction_bytes)
    if (saved['panel']!=panel or saved['holdout_family']!=family or set(saved['views'])!=set(score.VIEWS)
            or saved['training_tasks']!={k:list(SOURCES[k].tasks) for k in train}):
        raise ValueError('incorrect prediction pair for this held family')
    evaluation = {}
    for view in score.VIEWS:
        forecast = saved['views'][view]
        if (forecast['panel']!=panel or forecast['view']!=view or forecast['holdout_family']!=family
                or set(forecast['training_case_weights'])!=set(train) or set(forecast['cases'])!=set(held)):
            raise ValueError('missing or swapped training case, held case or view')
        outcomes = {}
        for k in held:
            prediction = forecast['cases'][k]
            if any(prediction[field]!=value for field,value in features[k].items()):
                raise ValueError('changed training features between prediction and evaluation')
            # Every raw size/B/S prediction at a common prefix must be the same
            # on the larger query grid. Separate PAVA projections need not coincide.
            for model in predict.FULL_MODELS:
                full = prediction['full']['predictions'][model]['y']
                common = prediction['common']['predictions'][model]['y']
                if any(not isclose(common[i],full[j],rel_tol=1e-12,abs_tol=1e-14)
                       for i,j in enumerate(cases[k]['common_indices_0based'])):
                    raise ValueError('common-point prediction changed with query support')
            response = extract_case(plan,k,target_reports[k],view,common_only=False)
            outcomes[k] = dict(features[k], **response, common_budgets=list(predict.GRID[k].common))
        evaluation[view] = score.evaluate_fold(forecast,outcomes)
    return dict(panel=panel, holdout_family=family, views=evaluation,
                held_tasks={k:list(SOURCES[k].tasks) for k in held})


def summarize_panel(pairs, panel):
    """Equal-weight case means within family, equal-weight families within each stratum."""
    expected = {'operational':score.REAL, 'with_synthetic':{**score.REAL,**score.SYNTHETIC}}[panel]
    results = {r['holdout_family']:r for r in pairs}
    if set(results)!=set(expected) or len(results)!=len(pairs):
        raise ValueError('missing or duplicate family')
    for family,r in results.items():
        if (r['panel']!=panel or set(r['views'])!=set(score.VIEWS)
                or r['held_tasks']!={k:list(SOURCES[k].tasks) for k in expected[family]}):
            raise ValueError('wrong panel or target tasks')
        for view,fold in r['views'].items():
            if (fold['view']!=view or fold['panel']!=panel or fold['holdout_family']!=family
                    or set(fold['cases'])!=set(expected[family])):
                raise ValueError('unaligned panel results')
    strata = {'operational':score.REAL}
    if panel=='with_synthetic':
        strata['synthetic']=score.SYNTHETIC
    rows = []
    for kind, families in strata.items():
        for view in score.VIEWS:
            for grid,models in [('common',score.COMMON),('full',score.FULL)]:
                for shape in ('predictions','nonincreasing'):
                    for model in models:
                        by_family = {}
                        for f,keys in families.items():
                            cases = results[f]['views'][view]['cases']
                            by_family[f] = fmean(cases[k][grid][shape]['metrics'][model]['E'] for k in keys)
                        rows.append(dict(holdout_type=kind,view=view,grid=grid,shape=shape,model=model,
                                         by_family=by_family,mean_E=fmean(by_family.values())))
    decision = None
    if panel=='operational':
        decision = score.decide_priority([results[f]['views']['all_network'] for f in score.REAL])
    return dict(panel=panel, summaries=rows, primary_screen=decision, scope='retrospective_only')
