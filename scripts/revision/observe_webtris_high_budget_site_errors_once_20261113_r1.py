"""One bounded JSON-only localization of three already published WebTRIS scores."""
import argparse
import inspect
import json
import math
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1ab_three_ready_routes_once_20261103_r1 as protocol

LOCAL, access = protocol.LOCAL, protocol.access
NAME = 'webtris_high_budget_site_error_20261113_r1'
CONTROLLER = 'scripts/revision/observe_webtris_high_budget_site_errors_once_20261113_r1.py'
SCOPE = 'logs/webtris_high_budget_site_error_scope_20261113_r1.json'
REVIEW = 'logs/webtris_high_budget_site_error_independent_review_20261113_r1.json'
BASE = LOCAL / ('logs/' + NAME)
OUTPUT = '/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/data/stage2_three_mature_retained_service_20261112_r1/webtris_l0'
BUDGETS = [372, 492, 520]
STATE = 'EXISTING_WEBTRIS_SITE_SCORE_LOCALIZATION_ONLY'


def summarize(scores, scope):
    """Aggregate existing score JSON only; no arrays, fit, prediction or I/O."""
    def close(value, expected, label):
        if (type(value) not in (int, float) or not math.isfinite(value)
                or type(expected) not in (int, float) or not math.isfinite(expected)
                or not math.isclose(value, expected, rel_tol=1e-10, abs_tol=1e-6)):
            raise ValueError('published scalar mismatch: ' + label)

    def finite_nonnegative(value, label):
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError('nonfinite or negative site error: ' + label)

    if len(scores) != 3 or [x.get('budget') for x in scores] != scope['budgets']:
        raise ValueError('three exact budgets in frozen order required')
    result, indexed, top_union = [], {}, set()
    first_axis = first_sentinels = previous_selected = None
    for score, expected in zip(scores, scope['sources']):
        k = score['budget']
        if (score.get('case'), score.get('unit'), k) != (scope['case'], scope['unit'], expected['budget']):
            raise ValueError('existing case/budget/unit differs')
        sites = score.get('sites', [])
        ids = [r.get('physical_id') for r in sites]
        if len(ids) != scope['N'] or any(type(x) is not str for x in ids) or len(set(ids)) != len(ids):
            raise ValueError('physical site axis is missing or nonunique')
        selected_list, sentinel_list = score['selected_physical_ids'], score['fixed_sentinel_physical_ids']
        selected, sentinels = set(selected_list), set(sentinel_list)
        if (len(selected_list) != k or len(selected) != k or not selected <= set(ids)
                or len(sentinel_list) != scope['sentinel_count'] or len(sentinels) != scope['sentinel_count']
                or not sentinels <= set(ids) or selected & sentinels):
            raise ValueError('selected/sentinel membership differs')
        if first_axis is None:
            first_axis, first_sentinels = ids, sentinels
        elif ids != first_axis or sentinels != first_sentinels or selected_list[:len(previous_selected)] != previous_selected:
            raise ValueError('cross-budget physical axis, sentinel set or nested prefix differs')
        previous_selected = selected_list
        by_id = dict(zip(ids, sites)); indexed[k] = (by_id, selected, sentinels)
        for site in sites:
            count = site['observed_count']
            if type(count) is not int or not 0 <= count <= scope['validation_rows']:
                raise ValueError('site observed count out of original calendar')
            fields = ('sum_squared_error', 'matched_reference_sum_squared_error', 'rmse', 'mae')
            if not count:
                if any(site.get(name) is not None for name in fields + ('skill',)) or site.get('skill_undefined_reason') != 'no_observed_truth':
                    raise ValueError('zero-observation site must remain explicitly unavailable')
                continue
            for name in fields:
                finite_nonnegative(site[name], name)
            close(site['rmse'], math.sqrt(site['sum_squared_error'] / count), 'site RMSE')
            ref = site['matched_reference_sum_squared_error']
            if ref:
                close(site['skill'], 1 - site['sum_squared_error'] / ref, 'site skill')
                if site.get('skill_undefined_reason') is not None:
                    raise ValueError('defined site skill has unavailable reason')
            elif site.get('skill') is not None or site.get('skill_undefined_reason') != 'zero_matched_reference_SSE':
                raise ValueError('zero-reference site skill definition differs')
            if site['physical_id'] in selected and (site['sum_squared_error'] != 0 or ref != 0):
                raise ValueError('observed retained site is not common supplied information')
        if set(score['views']) != {'all_network', 'fixed_sentinel', 'dynamic_unretained'}:
            raise ValueError('three original view names required')
        views = {}
        for name, population in (('all_network', set(ids)), ('fixed_sentinel', sentinels), ('dynamic_unretained', set(ids) - selected)):
            rows = [by_id[x] for x in ids if x in population]
            available = [r for r in rows if r['observed_count']]
            count = sum(r['observed_count'] for r in available)
            sse = math.fsum(r['sum_squared_error'] for r in available)
            ref = math.fsum(r['matched_reference_sum_squared_error'] for r in available)
            sae = math.fsum(r['mae'] * r['observed_count'] for r in available)
            value = dict(target_observation_count=count, sum_squared_error=sse,
                matched_reference_sum_squared_error=ref, rmse_original=math.sqrt(sse/count),
                mae_original=sae/count, skill=1-sse/ref,
                zero_observation_node_count=len(rows)-len(available))
            for recorded in (score['views'][name], expected['views'][name]):
                if (recorded['target_observation_count'] != count
                        or recorded['zero_observation_node_count'] != value['zero_observation_node_count']
                        or recorded['prediction_coverage_given_observed_truth'] != 1.0):
                    raise ValueError('original view counts or coverage differ')
                for field in ('sum_squared_error', 'matched_reference_sum_squared_error', 'rmse_original', 'mae_original', 'skill'):
                    close(value[field], recorded[field], name + '/' + field)
            views[name] = value
        top = sorted((r for r in sites if r['observed_count']), key=lambda r: (-r['sum_squared_error'], r['physical_id']))[:5]
        top_union.update(r['physical_id'] for r in top)
        result.append(dict(budget=k, views=views, top5_ids=[r['physical_id'] for r in top]))

    def compact(k, site_id):
        by_id, selected, sentinels = indexed[k]; row = by_id[site_id]
        total = next(r['views']['all_network']['sum_squared_error'] for r in result if r['budget'] == k)
        return dict(physical_id=site_id, observed_count=row['observed_count'],
            sum_squared_error=row['sum_squared_error'], SSE_share=(row['sum_squared_error']/total if row['observed_count'] else None),
            rmse=row['rmse'], mae=row['mae'], reference_SSE=row['matched_reference_sum_squared_error'],
            selected=site_id in selected, sentinel=site_id in sentinels)

    for row in result:
        row['top5'] = [compact(row['budget'], x) for x in row.pop('top5_ids')]
    union = [dict(physical_id=x, by_budget=[dict(budget=k, **compact(k, x)) for k in scope['budgets']]) for x in sorted(top_union)]
    return dict(state='EXISTING_WEBTRIS_SITE_SCORE_LOCALIZATION_ONLY', case=scope['case'], budgets=scope['budgets'],
        N=scope['N'], sentinel_count=scope['sentinel_count'], unit=scope['unit'],
        all_three_original_view_totals_agree=True, physical_axes_and_sentinel_sets_agree=True,
        results=result, top5_union=union, arrays_read=False, remote_files_written=False,
        prediction_or_model_recomputed=False, retuning_or_clipping=False, cause_established=False)


REMOTE_MAIN = r'''
scope=json.loads(sys.argv[1])
node=socket.gethostname().split('.',1)[0]
if (node,os.getuid(),os.getgid())!=('node004',1004,1008):raise RuntimeError('original node/account differs')
scores=[];sizes=[]
for row in scope['sources']:
 path=pathlib.Path(row['path'])
 with path.open('rb') as stream:body=stream.read(scope['max_source_bytes']+1)
 if not 0<len(body)<=scope['max_source_bytes']:raise RuntimeError('existing site JSON exceeds fixed2MiB bound')
 scores.append(json.loads(body));sizes.append(len(body))
report=summarize(scores,scope)
report.update(node=node,uid=os.getuid(),gid=os.getgid(),source_bytes=sizes)
body=json.dumps(report,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n'
if len(body.encode('utf-8'))>32768:raise RuntimeError('generated localization exceeds fixed32KiB response')
print(body,end='')
'''


def remote_source():
    return 'import json,math,os,pathlib,socket,sys\n' + inspect.getsource(summarize) + '\n' + REMOTE_MAIN


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def load_scope():
    scope = json.loads((LOCAL / SCOPE).read_text(encoding='utf-8'))
    review = json.loads((LOCAL / REVIEW).read_text(encoding='utf-8'))
    if ((review.get('independent'), review.get('reviewed_controller'), review.get('reviewed_scope')) != ('PASS', CONTROLLER, SCOPE)
            or scope.get('case') != 'webtris_l0' or scope.get('budgets') != BUDGETS
            or (scope.get('N'), scope.get('sentinel_count'), scope.get('validation_rows')) != (743,75,2016)
            or scope.get('unit') != 'vehicles_per_15_minute_reporting_interval'
            or scope.get('max_source_bytes') != 2097152 or scope.get('max_response_bytes') != 32768
            or [(r['budget'],r['path']) for r in scope['sources']] != [(k,OUTPUT+'/k%04d/score.json'%k) for k in BUDGETS]):
        raise RuntimeError('fixed new JSON-only scope and independent review required')
    return scope


def observe():
    scope = load_scope()
    save('intent', dict(state='CONSUMED_BEFORE_ONE_JSON_ONLY_REQUEST', scope=SCOPE, node='node004', budgets=BUDGETS))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(remote_source(), json.dumps(scope), environment={'PYTHONDONTWRITEBYTECODE':'1'})
        reply = session.node('node004', command, timeout=45)
        save('capture', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                             stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode('utf-8')) > 32768:
            raise RuntimeError('selected JSON-only request failed/incomplete; no replay or later request')
        report = json.loads(reply.stdout)
        if (report.get('state'),report.get('node'),report.get('uid'),report.get('gid'),report.get('case'),report.get('budgets')) != (STATE,'node004',1004,1008,'webtris_l0',BUDGETS):
            raise RuntimeError('generated localization identity differs')
    save('summary', report)
    return dict(state='NEW_EXISTING_SITE_JSON_LOCALIZATION_CAPTURED_NOT_CAUSAL_PROOF', summary=str(BASE.relative_to(LOCAL))+'.summary.json',
                generated_summary_not_copied_remote_original=True, scientific_or_model_execution=False)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=('observe',))
    args=parser.parse_args(argv);code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical project cwd required')
        report=observe();code=0
    except Exception as exc:
        report=dict(state='HOLD_NO_LATER_REMOTE_NO_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    save('disposition',report);print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
