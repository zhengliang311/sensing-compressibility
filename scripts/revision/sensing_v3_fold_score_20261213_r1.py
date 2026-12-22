"""Evaluation side of V3: score an already saved held-family prediction, never fit."""
from math import fsum, isclose, isfinite
from statistics import fmean

COMMON = ('global_median', 'domain_median', 'size', 'B', 'S')
FULL = ('size', 'B', 'S')
REAL = {'EPA': ('epa_88101_L1', 'epa_88101_L2'), 'EEA': ('eea_germany_L0',),
        'WebTRIS': ('webtris_m25_L0',)}
SYNTHETIC = {'TAMU': ('tamu_load_N1125',), 'SimBench': ('simbench_power_L0',)}
VIEWS = ('all_network', 'fixed_sentinel')


def error_curve(budgets, n, scale, observed, estimate):
    """Normalized mean absolute curve distance and largest optimistic RMSE miss."""
    if (not isfinite(scale) or scale <= 0 or len(budgets) < 2
            or len(estimate) != len(observed) or len(estimate) != len(budgets)
            or not all(type(b) is int and 0 < b <= n for b in budgets)
            or any(b <= a for a, b in zip(budgets, budgets[1:]))
            or not all(isfinite(v) and v >= 0 for arr in (observed,estimate) for v in arr)):
        raise ValueError('curve unavailable or unmatched loss support')
    residual = [y-p for y,p in zip(observed,estimate)]
    x = [b/n for b in budgets]
    distance = fsum((x[i+1]-x[i]) * (abs(v)+abs(residual[i+1]))/2
                    for i,v in enumerate(residual[:-1])) / (x[-1]-x[0])
    worst = max(0.0, max(residual))
    largest = max(map(abs,residual))
    reversals = [[budgets[i-1],budgets[i]] for i in range(1,len(budgets))
                 if (observed[i]-observed[i-1])*(estimate[i]-estimate[i-1]) < 0]
    return dict(E=distance/scale, error_original_units=distance, max_underestimate=worst/scale,
                max_underestimate_original_units=worst,
                max_absolute_error=largest/scale, max_absolute_error_original_units=largest,
                max_absolute_budgets=[b for b,v in zip(budgets,residual) if abs(v)==largest],
                opposite_slope_intervals=reversals,
                worst_budgets=[b for b,v in zip(budgets,residual) if worst>0 and v==worst])


def score_case(forecast, actual, view):
    """Actual has identifying metadata plus common_budgets, budgets and original RMSE."""
    for key in ('case_id','holdout_family','network_type','sentinel_policy','N','K','unit','s_tr'):
        if forecast[key] != actual[key]:
            raise ValueError('forecast and truth differ: '+key)
    if (view not in VIEWS or actual['view'] != view or len(actual['common_budgets']) != 8
            or len(actual['budgets']) != len(actual['rmse'])
            or not set(actual['common_budgets']) <= set(actual['budgets'])):
        raise ValueError('wrong view or incomplete common/full overlap')
    lookup = dict(zip(actual['budgets'], actual['rmse']))
    scale = actual['s_tr']
    if scale is None or not isfinite(scale) or scale <= 0:
        raise ValueError('training scale unavailable')
    out = {}
    for kind, models in [('common',COMMON),('full',FULL)]:
        grid = forecast[kind]
        b = grid['budgets']
        if (b != actual['common_budgets' if kind=='common' else 'budgets']
                or grid['fractions'] != [v/actual['N'] for v in b]
                or grid['below_K'] != [v < actual['K'] for v in b]):
            raise ValueError('budget identity differs on '+kind)
        obs = [lookup[v] for v in b]
        scored = dict(budgets=b, actual_rmse=obs)
        for mode in ('predictions','nonincreasing'):
            if set(grid[mode]) != set(models):
                raise ValueError('model panel is not complete')
            metrics = {}
            for name in models:
                p = grid[mode][name]
                if len(p['y']) != len(b) or any(not isclose(z*scale,r,rel_tol=1e-12,abs_tol=1e-14)
                                               for z,r in zip(p['y'],p['rmse'])):
                    raise ValueError('normalized and original predictions differ')
                if mode=='nonincreasing' and any(a<d for a,d in zip(p['y'],p['y'][1:])):
                    raise ValueError('nonincreasing sensitivity is not ordered')
                metrics[name] = error_curve(b,actual['N'],scale,obs,p['rmse'])
            scored[mode] = dict(metrics=metrics, paired={m:metrics[m]['E']-metrics['S']['E']
                                                       for m in models if m!='S'})
        out[kind] = scored
    out['common_to_full_sign_flips'] = {
        mode:[m for m in FULL if m!='S' and out['common'][mode]['paired'][m]*out['full'][mode]['paired'][m]<0]
        for mode in ('predictions','nonincreasing')}
    return out


def evaluate_fold(saved, actual_by_case):
    """Evaluate one held family after predictions are saved separately."""
    family, panel, view = (saved[k] for k in ('holdout_family','panel','view'))
    allowed = {'operational':REAL, 'with_synthetic':{**REAL, **SYNTHETIC}}[panel]
    cases = allowed[family]
    if set(saved['cases'])!=set(cases) or set(actual_by_case)!=set(cases):
        raise ValueError('incomplete or mixed held family')
    results = {}
    for case in cases:
        pred = saved['cases'][case]
        if pred['case_id']!=case or pred['holdout_family']!=family:
            raise ValueError('held case or family mismatch')
        results[case] = score_case(pred,actual_by_case[case],view)
    paired = {}
    for grid, models in [('common',COMMON), ('full',FULL)]:
        paired[grid] = {}
        for mode in ('predictions','nonincreasing'):
            paired[grid][mode] = {m:fmean(results[c][grid][mode]['paired'][m] for c in cases)
                                  for m in models if m!='S'}
    return dict(holdout_family=family, panel=panel, view=view, cases=results, paired=paired)


def decide_priority(folds):
    """Only operational, all-network, unconstrained, common-grid scores decide priority."""
    by_family = {r['holdout_family']:r for r in folds}
    if (len(folds)!=len(REAL) or set(by_family)!=set(REAL)
            or any(r['view']!='all_network' or r['panel']!='operational'
                   or set(r['cases'])!=set(REAL[f]) for f,r in by_family.items())):
        raise ValueError('need all three operational primary folds, with EPA held together')
    by_family = {f:by_family[f]['paired']['common']['predictions'] for f in REAL}
    refs = COMMON[:-1]
    if any(set(row)!=set(refs) or not all(map(isfinite,row.values())) for row in by_family.values()):
        raise ValueError('missing paired comparison')
    average = {m:fmean(row[m] for row in by_family.values()) for m in refs}
    deleted = {f:{m:fmean(by_family[g][m] for g in REAL if g!=f) for m in refs} for f in REAL}
    return dict(family_differences=by_family, equal_family_average=average, omit_one=deleted,
                prioritize_S=all(x>0 for x in average.values()) and all(d['B']>0 for d in deleted.values()),
                scope='retrospective_screen_only')
