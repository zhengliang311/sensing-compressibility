"""One Scheduleurm V3 fold, either predict or evaluate a prior prediction.

Install the five fold/response Python modules, the response and training plans
and the panel's independently accepted training packet in SNAPSHOT.  Only
the controller can authorize evaluation, after checking the matching original
prediction exit and small complete.json; pass that task as --prediction-task.
"""
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time

import numpy as np

import sensing_v3_fold_handoff_20261213_r1 as route


NAME = 'sensing_v3_fold_worker_20261213_r1'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
SNAPSHOT = ROOT/'code_snapshots'/NAME
DATA = ROOT/'data'
PYTHON = ROOT.parent/'conda_envs/scomp-py310/bin/python'
PLAN = 'sensing_v3_response_sources_20261213_r1.json'
TRAIN = 'sensing_v3_training_inputs_20261213_r1.json'
NODES = tuple(f'node{i:03}' for i in range(1, 7))
RUNTIME = dict(python='3.10.14', numpy='2.1.3')
STATE = dict(predict='FORECAST_SAVED_PENDING_ACCEPTANCE', evaluate='HELD_SCORES_SAVED_PENDING_ACCEPTANCE')


def specification(plan, panel, family, phase, prediction_task=None):
    if phase not in STATE or (phase == 'predict' and prediction_task is not None):
        raise ValueError('one phase only; prediction cannot take a preceding task')
    if phase == 'evaluate' and not re.fullmatch(r't\d+', prediction_task or ''):
        raise ValueError('evaluation requires the original accepted prediction task')
    responses = route.response_paths(plan, panel, family, phase)
    # Constrain the actual paths before opening any response summary.
    for case, paths in responses.items():
        row, = [c for c in plan['cases'] if c['case_id'] == case]
        base = DATA/plan['layouts'][row['layout']]['schema']/row['source_case']
        expected = ([base/'sample_lmmse'/shard for shard in ('low6','high5')]
                    if row['layout'] == 'epa' else [base])
        if list(paths.values()) != [str(d/'complete.json') for d in expected]:
            raise ValueError('response path differs from the named original producer')
    folder = DATA/NAME/panel/family
    output = folder/phase
    return dict(panel=panel, holdout_family=family, phase=phase, prediction_task=prediction_task,
                training_packet=str(SNAPSHOT/(panel+'.training.json')), response_inputs=responses,
                preceding=str(folder/'predict') if phase == 'evaluate' else None,
                output=str(output), complete=str(output/'complete.json'),
                artifact=str(output/('forecast.json' if phase == 'predict' else 'scores.json')),
                resources=dict(cpu_cores=1, ram_mib=4096, timeout_seconds=3600))


def accepted_features(packet, training, panel, family):
    """A new acceptance packet, not a check_training_report candidate relabelled in place."""
    train, held = route.predict.split_cases(family, panel)
    cases = packet['cases']
    if set(packet) != {'panel','cases'} or packet['panel'] != panel or set(cases) != set(train + held):
        raise ValueError('wrong training panel')
    known = {r['case_id']:r for r in training['cases']}
    keys = {'case_id','task_id','fit_task','features','unavailable','same_fit_variance',
            'scientific_acceptance','main_record','independent_record'}
    features, tasks = {}, set()
    for k, row in cases.items():
        if (set(row) != keys or row['case_id'] != k or row['fit_task'] != known[k]['fit_task']
                or not re.fullmatch(r't\d+', row['task_id']) or row['task_id'] in tasks
                or row['scientific_acceptance'] is not True or row['same_fit_variance'] is not True
                or row['unavailable'] != [] or not row['main_record'] or not row['independent_record']
                or row['main_record'] == row['independent_record']):
            raise ValueError('missing or inconsistent accepted training evidence for '+k)
        features[k] = row['features']
        route.predict._check_features(k, features[k])
        if any(features[k][key] != known[k][key] for key in ('K','unit','N','sentinel_policy')):
            raise ValueError('wrong original training features for '+k)
        tasks.add(row['task_id'])
    return features


def _publish(path, value):
    body = (json.dumps(value, sort_keys=True, allow_nan=False, separators=(',',':'))+'\n').encode()
    with path.open('xb') as out:
        out.write(body)
    return len(body)


def _read(path):
    return json.loads(path.read_bytes())


def _prior(plan, spec, directory, packet):
    prior = specification(plan, spec['panel'], spec['holdout_family'], 'predict')
    report = _read(directory/'complete.json')
    if (report['schema'] != NAME or report['state'] != STATE['predict'] or report['spec'] != prior
            or report['scheduler_task_id'] != spec['prediction_task'] or report['training'] != packet
            or report['node'] not in NODES or report['runtime'] != RUNTIME):
        raise ValueError('wrong preceding task, training packet or prediction scope')
    body = (directory/'forecast.json').read_bytes()
    pair = json.loads(body)
    train, held = route.predict.split_cases(spec['holdout_family'], spec['panel'])
    if (len(body) != report['artifact_bytes'] or pair['panel'] != spec['panel']
            or pair['holdout_family'] != spec['holdout_family']
            or pair['training_tasks'] != {k:list(route.SOURCES[k].tasks) for k in train}
            or set(pair['views']) != set(route.predict.VIEWS)
            or any(set(v['cases']) != set(held) for v in pair['views'].values())):
        raise ValueError('incomplete or mixed prediction')
    return body


def execute(plan, training, packet, spec, task, node):
    """Use only predeclared files."""
    import resource
    started = time.monotonic()
    panel, family, phase = spec['panel'], spec['holdout_family'], spec['phase']
    if spec != specification(plan, panel, family, phase, spec['prediction_task']):
        raise ValueError('changed inputs')
    features = accepted_features(packet, training, panel, family)
    if phase == 'evaluate':
        if spec['prediction_task'] == task:
            raise ValueError('cannot predict and evaluate in the same task')
        forecast = _prior(plan, spec, Path(spec['preceding']), packet)
    Path(spec['output']).mkdir(parents=True, exist_ok=False)
    reports = {k:{t:_read(Path(f)) for t,f in files.items()} for k, files in spec['response_inputs'].items()}
    if phase == 'predict':
        result = route.predict_pair(plan, features, reports, panel=panel, family=family)
    else:
        result = route.evaluate_pair(plan, features, forecast, reports, panel=panel, family=family)
    size = _publish(Path(spec['artifact']), result)
    report = dict(schema=NAME, state=STATE[phase], spec=spec, scheduler_task_id=task,
                  node=node, uid=1004, gid=1008, training=packet, artifact_bytes=size,
                  runtime=dict(python=sys.version.split()[0], numpy=np.__version__),
                  max_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                  elapsed_seconds=time.monotonic()-started, future_read=False, scientific_acceptance=False)
    _publish(Path(spec['complete']), report)
    return report


def main():
    import resource
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--panel', choices=('operational','with_synthetic'), required=True)
    parser.add_argument('--family', required=True)
    parser.add_argument('--phase', choices=tuple(STATE), required=True)
    parser.add_argument('--prediction-task')
    args = parser.parse_args()
    task, node = os.environ.get('SCHEDULEURM_TASK_ID',''), socket.gethostname().split('.',1)[0]
    if (not re.fullmatch(r't\d+',task) or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN')
            or node not in NODES or (os.getuid(),os.getgid()) != (1004,1008)
            or Path.cwd().resolve() != Path(str(ROOT)).resolve()
            or Path(__file__).resolve() != Path(str(SNAPSHOT/(NAME+'.py'))).resolve()
            or Path(sys.executable).resolve() != Path(str(PYTHON)).resolve()
            or dict(python=sys.version.split()[0],numpy=np.__version__) != RUNTIME
            or any(os.environ.get(k) != '1' for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'))):
        raise RuntimeError('requires the approved Scheduleurm compute-node context')
    plan = _read(Path(str(SNAPSHOT/PLAN)))
    spec = specification(plan,args.panel,args.family,args.phase,args.prediction_task)
    memory = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()
                  if line.startswith('MemAvailable:'))
    required = spec['resources']['ram_mib'] * 1024
    if memory < required or not os.sched_getaffinity(0):
        raise RuntimeError('insufficient memory or CPU')
    _, hard = resource.getrlimit(resource.RLIMIT_AS)
    resource.setrlimit(resource.RLIMIT_AS,(required*1024,hard))
    report = execute(plan,_read(Path(str(SNAPSHOT/TRAIN))),_read(Path(spec['training_packet'])),spec,task,node)
    print(json.dumps(dict(state=report['state'],complete=spec['complete'])), flush=True)


if __name__ == '__main__':
    main()
