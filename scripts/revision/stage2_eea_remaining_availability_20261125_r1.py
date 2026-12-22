"""Count remaining EEA training-input patterns; no calibration or held data read."""
from __future__ import annotations
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time

NAME='stage2_eea_remaining_availability_20261125_r1'
ORIGINAL_NAME='stage2_eea_train_only_tikhonov_calibration_20261125_r1'
ROOT=PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON=ROOT.parent/'conda_envs/scomp-py310/bin/python'
SNAPSHOT,OUTPUT=ROOT/'code_snapshots'/NAME,ROOT/'data'/NAME
ORIGINAL_SNAPSHOT=ROOT/'code_snapshots'/ORIGINAL_NAME
ORIGINAL_SOURCE=ORIGINAL_SNAPSHOT/(ORIGINAL_NAME+'.py')
ORIGINAL_CONFIG=ORIGINAL_SNAPSHOT/(ORIGINAL_NAME+'.json')
TRAIN_BINDER=ROOT/'code_snapshots/stage2_three_mature_train_only_covariance_20261110_r1/stage2_three_mature_train_only_covariance_20261110_r1.py'
CORE=ROOT/'code_snapshots/stage2_epa_88101_train_only_tikhonov_calibration_20261108_r1/stage2_train_only_graph_signal_validation.py'
BOUNDARY=ROOT/'data/stage1b_eea_germany_calendar_boundary_20261017_r1'
GRAPH=ROOT/'data/stage1b_eea_air_graph_20261017_r1__full_training'
GUIDANCE=ROOT/'data/stage1b_source_bound_train_only_guidance_20261020_r2__eea_l0'
PARTITION=ROOT/'data/stage2_three_mature_random_sentinel_ids_20261111_r1/three_cases'
CASE,N,ROWS,OBSERVED='eea_l0',146,35064,4949852
BUDGETS=(7,15,22,29,44,52,73,77,102,103,129)
BLOCKS=(('training2018',0,8760),('training2019',8760,17520),('training2020',17520,26304),('training2021',26304,35064))
PATTERN_LIMIT=4096
NODES=tuple('node%03d'%i for i in range(1,7))
MEMORY_BYTES=4*1024**3
STATE='EEA_REMAINING_TRAINING_AVAILABILITY_PUBLISHED_NOT_CALIBRATION'


def binding_definition():
    return dict(schema=NAME,case=CASE,N=N,training_rows=ROWS,observed_training_cells=OBSERVED,
        training_window_utc=['2018-01-01T00:00:00Z','2022-01-01T00:00:00Z'],
        original_calibration_source=ORIGINAL_SOURCE.as_posix(),original_calibration_config=ORIGINAL_CONFIG.as_posix(),
        original_k3_task='t38208',remaining_budgets=list(BUDGETS),excluded_accepted_budget=3,
        training_blocks=[dict(id=name,row_slice=[a,b]) for name,a,b in BLOCKS],
        original_pattern_limit=PATTERN_LIMIT,pattern_definition='distinct original retained-mask rows, packbits little-endian, per budget and training year',
        empty_input_definition='hour with no originally observed retained station; remains a target-scoring hour when unretained truth exists',
        input_scope='original training mask, physical/time/ranking/sentinel axes and small original metadata only',
        no_model_values_or_operator_read=True,no_calibration_or_prediction=True,validation_or_future_read=False,
        ranking_or_partition_changed=False,remaining_calibration_released=False,
        execution=dict(cpu_cores=1,ram_mib=4096,virtual_limit_bytes=MEMORY_BYTES,timeout_seconds=300,
            blas_threads=1,allowed_nodes=list(NODES),max_auto_retry=0,result_sync=False),output=OUTPUT.as_posix())


def source_inputs():
    items={
        'original_calibration_source':(ORIGINAL_SOURCE,65536),'original_calibration_config':(ORIGINAL_CONFIG,32768),
        'training_binding_source':(TRAIN_BINDER,65536),'mathematical_core':(CORE,131072),
        'boundary_manifest':(BOUNDARY/'full_training/manifest.json',32768),'boundary_complete':(BOUNDARY/'complete.json',32768),
        'guidance_complete':(GUIDANCE/'complete.json',32768),'graph_complete':(GRAPH/'complete.json',65536),
        'partition_complete':(PARTITION/'complete.json',32768),
        'mask':(BOUNDARY/'full_training/train_observed.npy',ROWS*N+512),
        'timestamps':(BOUNDARY/'full_training/train_timestamps_us.npy',ROWS*8+512),
        'ids':(BOUNDARY/'full_training/node_ids.npy',N*28+512),'graph_ids':(GRAPH/'node_ids.npy',N*28+512),
        'ranking':(PARTITION/CASE/'constrained_ranking_rows.npy',N*8+512),
        'sentinels':(PARTITION/CASE/'fixed_sentinel_row_positions.npy',15*8+512)}
    return {role:dict(path=path.as_posix(),max_bytes=limit) for role,(path,limit) in items.items()}


def import_file(name,path):
    spec=importlib.util.spec_from_file_location(name,str(path));module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module;spec.loader.exec_module(module);return module


def load_modules():
    original=import_file('eea_availability_original_calibration',ORIGINAL_SOURCE)
    training=import_file('eea_availability_original_training',TRAIN_BINDER)
    core=import_file('eea_availability_original_core',CORE)
    if (tuple(original.BUDGETS)!=(3,*BUDGETS) or tuple(original.BLOCKS)!=BLOCKS or original.CASE!=CASE
            or original.N!=N or original.ROWS!=ROWS or tuple(original.LAMBDAS)!=(1e-4,1e-3,.01,.1,1.,10.,100.)
            or core.MAX_UNIQUE_AVAILABILITY_PATTERNS!=PATTERN_LIMIT
            or training.specification(CASE)['count']!=OBSERVED):
        raise ValueError('original EEA budget/year/axis/pattern limit differs')
    return original,training,core


def load_math():
    """Existing controller software-import hook; no real arrays are opened."""
    original,training,core=load_modules()
    return dict(original_calibration_source=str(Path(original.__file__).resolve()),
        training_binding_source=str(Path(training.__file__).resolve()),mathematical_core=str(Path(core.__file__).resolve()),
        original_pattern_limit=core.MAX_UNIQUE_AVAILABILITY_PATTERNS)


def profile(mask,ranking,budgets,blocks,*,np):
    """Pure mask calculation; report excess patterns rather than altering the cap."""
    if mask.ndim!=2 or mask.dtype!=np.bool_ or ranking.dtype!=np.int64 or ranking.shape!=(mask.shape[1],):
        raise ValueError('boolean observation mask and complete int64 ranking required')
    if not np.array_equal(np.sort(ranking),np.arange(mask.shape[1],dtype=np.int64)):
        raise ValueError('ranking must preserve every original station once')
    if any(k<1 or k>=mask.shape[1] for k in budgets) or len(set(budgets))!=len(budgets):
        raise ValueError('unique proper original budgets required')
    if not blocks or blocks[0][1]!=0 or blocks[-1][2]!=len(mask) or any(
            a>=b or (index and a!=blocks[index-1][2]) for index,(_,a,b) in enumerate(blocks)):
        raise ValueError('training-year blocks must exactly partition the mask')
    rows=[];budget_rows=[]
    for k in budgets:
        own=[]
        for year,a,b in blocks:
            selected=mask[a:b,ranking[:k]]
            _,counts=np.unique(np.packbits(selected,axis=1,bitorder='little'),axis=0,return_counts=True)
            empty=int(np.count_nonzero(~selected.any(axis=1)))
            total=int(mask[a:b].sum());retained=int(selected.sum());target=total-retained
            if target<=0:raise ValueError('training block has no originally observed unretained target')
            entry=dict(budget=int(k),year=year,rows=b-a,availability_patterns=len(counts),empty_input_rows=empty,
                largest_pattern_rows=int(counts.max()),selected_observed_count=retained,
                unretained_scored_count=target,pattern_limit=PATTERN_LIMIT,within_pattern_limit=len(counts)<=PATTERN_LIMIT,
                nonempty_factorizations_per_lambda=len(counts)-int(empty>0))
            own.append(entry);rows.append(entry)
        budget_rows.append(dict(budget=int(k),within_all_year_limits=all(row['within_pattern_limit'] for row in own),
            maximum_year_patterns=max(row['availability_patterns'] for row in own),
            total_empty_input_rows=sum(row['empty_input_rows'] for row in own),
            pooled_unretained_scored_count=sum(row['unretained_scored_count'] for row in own),
            seven_lambda_factorization_coordinates=7*sum(row['nonempty_factorizations_per_lambda'] for row in own)))
    return rows,budget_rows


def read_mask_axes(original,training,*,np):
    inputs=source_inputs()
    def path(role):
        item=inputs[role];value=Path(item['path'])
        if not 0<value.stat().st_size<=item['max_bytes']:raise ValueError('original bounded training input differs: '+role)
        return value
    metadata={role:json.loads(path(role).read_text(encoding='utf-8')) for role in
        ('original_calibration_config','boundary_manifest','boundary_complete','guidance_complete','graph_complete','partition_complete')}
    if metadata['original_calibration_config']!=original.binding_definition():raise ValueError('installed original calibration config differs')
    training.validate_metadata(CASE,metadata['boundary_manifest'],metadata['boundary_complete'],metadata['guidance_complete'])
    original.bind_graph(metadata['graph_complete'])
    arrays={role:np.load(path(role),mmap_mode='r',allow_pickle=False) for role in ('mask','timestamps','ids','graph_ids','ranking','sentinels')}
    mask,ticks,ids=arrays['mask'],arrays['timestamps'],arrays['ids']
    if (mask.shape!=(ROWS,N) or mask.dtype!=np.bool_ or int(mask.sum())!=OBSERVED
            or ids.shape!=(N,) or ids.dtype!=np.dtype('U7') or len(np.unique(ids))!=N
            or arrays['graph_ids'].dtype!=ids.dtype or not np.array_equal(arrays['graph_ids'],ids)
            or ticks.shape!=(ROWS,) or ticks.dtype!=np.int64
            or ticks[0]!=int(np.datetime64('2018-01-01T00:00:00','us').astype(np.int64))
            or ticks[-1]!=int(np.datetime64('2021-12-31T23:00:00','us').astype(np.int64))
            or not np.all(np.diff(ticks)==3600*1000000)):
        raise ValueError('original EEA training mask/physical axis/calendar differs')
    ranking=original.bind_partition(metadata['partition_complete'],ids,arrays['ranking'],arrays['sentinels'],np=np)
    return mask,ranking


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--write',action='store_true')
    if not parser.parse_args(argv).write:
        print(json.dumps(binding_definition()));return 0
    import numpy as np
    import scipy
    import resource
    node=socket.gethostname().split('.',1)[0];task=os.environ.get('SCHEDULEURM_TASK_ID','')
    if (node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or not re.fullmatch(r't\d+',task)
            or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN') or Path.cwd()!=Path(ROOT.as_posix())
            or Path(sys.executable).resolve()!=Path(PYTHON.as_posix()).resolve()
            or Path(__file__).resolve()!=Path((SNAPSHOT/(NAME+'.py')).as_posix()).resolve()
            or (sys.version.split()[0],np.__version__,scipy.__version__)!=('3.10.14','2.1.3','1.13.1')
            or any(os.environ.get(key)!='1' for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'))):
        raise RuntimeError('fixed Scheduleurm node/task/runtime/source differs')
    if json.loads(Path((SNAPSHOT/(NAME+'.json')).as_posix()).read_text())!=binding_definition():raise ValueError('profile config differs')
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,MEMORY_BYTES));start=time.monotonic()
    original,training,core=load_modules();mask,ranking=read_mask_axes(original,training,np=np)
    rows,budgets=profile(mask,ranking,BUDGETS,BLOCKS,np=np)
    report=dict(schema=NAME,state=STATE,case=CASE,scheduler_task_id=task,node=node,uid=1004,gid=1008,
        definition=binding_definition(),original_k3_task='t38208',coordinates=len(rows),budget_count=len(budgets),
        observed_training_cells=int(mask.sum()),rows=rows,budget_summaries=budgets,
        all_budgets_within_pattern_limit=all(row['within_all_year_limits'] for row in budgets),
        eligible_budgets=[row['budget'] for row in budgets if row['within_all_year_limits']],
        blocked_budgets=[row['budget'] for row in budgets if not row['within_all_year_limits']],
        elapsed_seconds=time.monotonic()-start,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        runtime=dict(python=sys.version.split()[0],numpy=np.__version__,scipy=scipy.__version__),
        original_mask_and_axis_array_roles=['mask','timestamps','ids','graph_ids','ranking','sentinels'],
        no_model_values_or_operator_read=True,no_calibration_or_prediction=True,validation_or_future_read=False,
        original_k3_recomputed=False,remaining_calibration_released=False)
    body=(json.dumps(report,sort_keys=True,allow_nan=False,separators=(',',':'))+'\n').encode()
    if len(body)>32768:raise ValueError('availability summary exceeds original small bound')
    directory=Path(OUTPUT.as_posix());directory.mkdir(parents=True,exist_ok=False)
    with (directory/'complete.json').open('xb') as stream:stream.write(body)
    print(json.dumps(dict(state=STATE,complete=(OUTPUT/'complete.json').as_posix())),flush=True);return 0


if __name__=='__main__':raise SystemExit(main())
