"""L2 training-asset ownership plan, reusing the accepted sixteen pilot owners."""
import argparse
import importlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time
from types import SimpleNamespace

import numpy as np

NAME='stage2_epa_l2_fault_plan_20261126_r1'
ROOT=PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON=ROOT.parent/'conda_envs/scomp-py310/bin/python'
CASE='L2__full_training'
SNAPSHOT=ROOT/'code_snapshots'/NAME
OUTPUT=ROOT/'data'/NAME/CASE/'owner_plan'
BATCH_OUTPUT=OUTPUT.parent/'batches'
PANEL_NAME='stage2_epa_persistent_fault_panel_20261125_r2'
PANEL_SOURCE=ROOT/'code_snapshots'/PANEL_NAME/(PANEL_NAME+'.py')
PILOT_OUTPUT=ROOT/'data'/PANEL_NAME/CASE/'pilot_k0272'
CALIBRATION_NAME='stage2_epa_88101_l2_lazy_tikhonov_calibration_20261108_r1'
CALIBRATION_SHARDS={'low6':('t30759',[6,16,31,47,62,94]),'k136':('t30760',[136]),
    'k156':('t30762',[156]),'k204':('t30763',[204]),'k218':('t30765',[218]),'k272':('t30766',[272])}
BUDGETS=(6,16,31,47,62,94,136,156,204,218,272)
LAMBDAS={6:1.,16:10.,31:10.,**{k:1e-4 for k in BUDGETS[3:]}}
NODES=tuple('node%03d'%i for i in range(1,7))
MEMORY_BYTES=4*1024**3
MAX_NEW_OWNERS=32
STATE='L2_TRAINING_ASSET_FAULT_OWNER_PLAN_PUBLISHED_NOT_SCORED'


def specification():
    return dict(case=CASE,output=OUTPUT.as_posix(),complete=(OUTPUT/'complete.json').as_posix(),
        resources=dict(cpu_cores=1,ram_mib=4096,timeout_seconds=3600),
        expected_complete=dict(schema=NAME,state=STATE,case=CASE,nominal_fault_coordinates=8800,
            random_replicates=99,normal_reference_coordinates=22,accepted_pilot_task='t38232',
            accepted_pilot_owner_coordinates=16,accepted_pilot_recomputed=False,
            original_sample_fit_task='t28713',original_graph_task='t26960',calibration_shards=6,
            training_assets_only=True,validation_payload_read=False,prediction_or_scoring_performed=False,
            future_read=False,computation_batches_released=False,max_new_owners_per_batch=32))


def definition():
    return dict(schema=NAME,root=ROOT.as_posix(),python=PYTHON.as_posix(),snapshot=SNAPSHOT.as_posix(),
        output=OUTPUT.as_posix(),specification=specification(),case=CASE,N=312,K=272,sentinel_count=40,
        case_code=602,original_budgets=list(BUDGETS),methods=['sample_lmmse','tikhonov'],
        views=['all_network','fixed_sentinel'],positive_percents=[5,10,20,30],random_replicates=99,
        frozen_panel_source=PANEL_SOURCE.as_posix(),accepted_pilot=PILOT_OUTPUT.as_posix(),
        calibration_shards={k:dict(task_id=t,budgets=b,path=(ROOT/'data'/CALIBRATION_NAME/CASE/k/'complete.json').as_posix())
            for k,(t,b) in CALIBRATION_SHARDS.items()},
        original_lambda_by_budget=[dict(budget=k,selected_lambda=LAMBDAS[k]) for k in BUDGETS],
        training_asset_roles=['accepted_ID_metadata','fit_ids','graph_ids','ranking','full_basis','graph_complete','accepted_fit_metadata'],
        owner_key='case,original_budget,method,sorted_failed_physical_IDs',
        ownership_order='accepted L2 pilot first, then original base(random00,leverage), random01..98',
        grouping='After constructing actual unique owners, group by original budget and at most32 new owners; aliases retain1/99 random weight',
        batch_output=BATCH_OUTPUT.as_posix(),initial_batch_resources=dict(cpu_cores=1,ram_mib=4096,timeout_seconds=14400),
        batch_cost_basis='Accepted16-owner L2 pilot585.9619787940755seconds;32 is initial grouping, not measured batch runtime or an extension of the time limit',
        execution=dict(allowed_nodes=list(NODES),blas_threads=1,virtual_limit_bytes=MEMORY_BYTES,max_auto_retry=0,result_sync=False),
        future_read=False,computation_batches_released=False,normal_prediction_recomputed=False)


def modules(*,production=False):
    if production:
        spec=importlib.util.spec_from_file_location(PANEL_NAME,PANEL_SOURCE.as_posix())
        panel=importlib.util.module_from_spec(spec);sys.modules[spec.name]=panel;spec.loader.exec_module(panel)
    else:
        sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
        panel=importlib.import_module('scripts.revision.'+PANEL_NAME)
    return dict(panel.modules(production=production),panel=panel)


def source_bindings_expected():
    service=ROOT/'code_snapshots/stage2_epa_88101_validation_service_20261109_r1/scripts/revision'
    names=dict(files='stage2_epa_88101_service_file_binding_20261109_r1',
        service='stage2_epa_88101_retained_prediction_service_20261108_r1',scoring='stage2_epa_guideline_scoring_20261109_r1')
    result={role:(service/(name+'.py')).as_posix() for role,name in names.items()}
    pilot='stage2_epa_persistent_fault_pilot_20261125_r1';daily='stage2_epa_matched_placement_scoring_20261115_r1'
    result.update(panel=PANEL_SOURCE.as_posix(),pilot=(ROOT/'code_snapshots'/pilot/(pilot+'.py')).as_posix(),
        fault=(ROOT/'code_snapshots'/pilot/'stage2_epa_persistent_fault_inputs_20261125_r1.py').as_posix(),
        daily=(ROOT/'code_snapshots'/daily/(daily+'.py')).as_posix())
    return result


def source_inputs(*,math=None):
    math=modules() if math is None else math
    original=math['files'].source_inputs(CASE)
    values={key:original[key] for key in definition()['training_asset_roles']}
    values.update(pilot_manifest=dict(path=(PILOT_OUTPUT/'fault_manifest.json').as_posix(),max_bytes=65536),
        pilot_complete=dict(path=(PILOT_OUTPUT/'complete.json').as_posix(),max_bytes=32768),
        frozen_panel_source=dict(path=PANEL_SOURCE.as_posix(),max_bytes=32768))
    for shard,item in definition()['calibration_shards'].items():
        values['calibration_'+shard]=dict(path=item['path'],max_bytes=32768)
    return values


def bind_calibration(reports,service):
    if set(reports)!=set(CALIBRATION_SHARDS):raise ValueError('all six original L2 calibration sources required')
    selected={}
    for shard,(task,budgets) in CALIBRATION_SHARDS.items():
        report=reports[shard]
        if (report.get('schema'),report.get('state'),report.get('scheduler_task_id'),report.get('case'),report.get('shard'),
            report.get('validation_2022_or_future_read'))!=(CALIBRATION_NAME,
            'TRAIN_ONLY_L2_TIKHONOV_SHARD_PUBLISHED_PENDING_COMPLETE_SIX_SHARD_JOIN',task,CASE,shard,False):
            raise ValueError('original six-shard calibration identity differs')
        rows=report.get('selected_lambda_by_budget',[])
        if [r['budget'] for r in rows]!=budgets:raise ValueError('original shard budget coverage differs')
        for row in rows:
            k=row['budget']
            if k in selected:raise ValueError('duplicate original budget calibration')
            selected[k]=row['selected_lambda']
    if selected!=LAMBDAS or selected!=service.SELECTED_LAMBDAS[CASE]:
        raise ValueError('full original per-budget L2 lambdas differ; k272 cannot replace lower-budget calibration')
    return [dict(budget=k,selected_lambda=selected[k]) for k in BUDGETS]


def load_binding(math,sources):
    files=math['files'];files._compute_node()
    ids=np.load(files._path(sources,'fit_ids'),mmap_mode='r',allow_pickle=False)
    graph_ids=np.load(files._path(sources,'graph_ids'),mmap_mode='r',allow_pickle=False)
    rank=math['service'].identity.bind_IDs(CASE,files._json(sources,'accepted_ID_metadata'),ids,np=np)
    saved=np.load(files._path(sources,'ranking'),mmap_mode='r',allow_pickle=False)
    graph=files._json(sources,'graph_complete');fit=files._json(sources,'accepted_fit_metadata')
    if (graph.get('scheduler_task_id')!='t26960' or not np.array_equal(ids,graph_ids) or not np.array_equal(rank,saved)
        or len(ids)!=312 or (fit.get('scheduler_task_id'),fit.get('case'),fit.get('state'),fit.get('validation_or_future_read'))!=(
            't28713',CASE,'TRAIN_ONLY_SHRINKAGE_COVARIANCE_PUBLISHED_NOT_SERVICE_ACCEPTANCE',False)):
        raise ValueError('original L2 training graph/fit/IDs/ranking differ')
    basis=files._array(sources,'full_basis',graph['artifacts'],'node_basis.npy',(312,312),'float64')
    return SimpleNamespace(case=CASE,K_op=272,physical_ids=ids,complete_ranking=rank,
        sentinel_rows=rank[272:],stage1_low_frequency_basis=basis[:,:272])


def make_plan(binding,manifest,complete,calibration,math):
    panel=math['panel']
    if manifest!=panel.l2_manifest(binding,math):raise ValueError('original L2 pilot physical failure sets differ')
    if (complete.get('schema'),complete.get('scheduler_task_id'),complete.get('case'),complete.get('original_budget'),
        complete.get('coordinates'),complete.get('daily_columns'),complete.get('future_read'))!=(PANEL_NAME,'t38232',CASE,272,16,32,False):
        raise ValueError('original accepted L2 pilot identity differs')
    owners={};index={};ledger=[]
    def identity(k,m,ids):return (CASE,k,m,tuple(ids))
    scenarios={s['scenario_id']:s for s in manifest['scenarios']};columns=[]
    for row in complete['records']:
        own=scenarios[row['scenario']];method=row['method'];ids=own['failed_physical_ids']
        fam='leverage' if own['family']=='leverage' else 'random'
        key=panel.coordinate(CASE,272,fam,0,own['nominal_percent'],method);ident=identity(272,method,ids)
        if (method not in panel.METHODS or row['status']!='computed' or row['owner_key']!=row['coordinate_key']
            or row['coordinate_key']!=row['scenario']+'/'+method or ident in index):raise ValueError('pilot direct-owner layout differs')
        index[ident]=key;columns.extend(row['daily_columns'])
        owners[key]=dict(owner_key=key,case=CASE,original_budget=272,method=method,failed_physical_ids=ids,
            failed_rows=own['failed_rows'],owner_batch='accepted_l2_pilot',source_directory=PILOT_OUTPUT.as_posix(),
            daily_columns=row['daily_columns'],original_task='t38232')
    if len(owners)!=16 or sorted(columns)!=list(range(32)):raise ValueError('pilot16 owners/32 daily columns differ')
    priorities=panel.priorities(binding,range(99))
    for scenario_block,reps in panel.BLOCKS.items():
        groups=[('random',rep,priorities['random%02d'%rep]) for rep in reps]
        if scenario_block=='base':groups.append(('leverage',None,priorities['leverage']))
        for family,rep,priority in groups:
            for budget in BUDGETS:
                for percent in panel.PERCENTS:
                    fault=panel.scenario(binding,priority,budget,percent,math['fault'])
                    for method in panel.METHODS:
                        key=panel.coordinate(CASE,budget,family,rep,percent,method)
                        ident=identity(budget,method,fault['failed_physical_ids'])
                        if ident not in index:
                            index[ident]=key
                            owners[key]=dict(owner_key=key,case=CASE,original_budget=budget,method=method,
                                failed_physical_ids=fault['failed_physical_ids'],failed_rows=fault['failed_rows'],daily_columns=None)
                        ledger.append(dict(coordinate_key=key,case=CASE,original_budget=budget,method=method,family=family,
                            replicate=rep,nominal_percent=percent,failed_count=fault['failed_count'],realized_fraction=fault['realized_fraction'],
                            scenario_block=scenario_block,owner_key=index[ident],weight_numerator=1,weight_denominator=99 if family=='random' else 1))
    if len(ledger)!=8800 or len({r['coordinate_key'] for r in ledger})!=8800:raise ValueError('L2 nominal8800 scope differs')
    batches={}
    for budget in BUDGETS:
        keys=[key for key,own in owners.items() if own['original_budget']==budget and own.get('owner_batch')!='accepted_l2_pilot']
        for start in range(0,len(keys),MAX_NEW_OWNERS):
            batch='k%04d_p%03d'%(budget,start//MAX_NEW_OWNERS);part=keys[start:start+MAX_NEW_OWNERS]
            batches[batch]=dict(original_budget=budget,owner_keys=part,new_owner_coordinates=len(part),
                output=(BATCH_OUTPUT/batch).as_posix())
            for key in part:owners[key].update(owner_batch=batch,source_directory=batches[batch]['output'])
    for row in ledger:
        own=owners[row['owner_key']]
        if (own['case'],own['original_budget'],own['method'])!=(CASE,row['original_budget'],row['method']):
            raise ValueError('cross-case/budget/method alias')
        row['owner_batch']=own['owner_batch']
    return dict(schema=NAME,case=CASE,physical_ids=binding.physical_ids.tolist(),complete_training_ranking=binding.complete_ranking.tolist(),
        fixed_sentinel_rows=binding.sentinel_rows.tolist(),full_candidate_priorities={k:v.tolist() for k,v in priorities.items()},
        owners=owners,ledger=ledger,batches=batches,original_lambda_by_budget=calibration,
        normal_references=[dict(case=CASE,original_budget=k,method=m,source_task='t30919',source_directory=panel.NORMAL.as_posix())
            for k in BUDGETS for m in panel.METHODS],all_random_replicates_retained=99,
        peer_results_needed_to_compute_own_rows=False,all_owner_results_required_for_final_merge=True,future_read=False)


def run_plan(*,task,node,math,runtime,directory):
    import resource
    started=time.monotonic();sources=source_inputs(math=math);pilot=math['pilot']
    calibration=bind_calibration({s:pilot.read_json(sources['calibration_'+s]['path']) for s in CALIBRATION_SHARDS},math['service'])
    binding=load_binding(math,sources)
    plan=make_plan(binding,pilot.read_json(sources['pilot_manifest']['path'],limit=65536),
        pilot.read_json(sources['pilot_complete']['path']),calibration,math)
    pilot._write_json(directory/'owner_plan.json',plan)
    report=dict(specification()['expected_complete'],scheduler_task_id=task,node=node,uid=1004,gid=1008,runtime=runtime,
        elapsed_seconds=time.monotonic()-started,worker_peak_rss_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        unique_owner_coordinates=len(plan['owners']),new_owner_coordinates=len(plan['owners'])-16,
        logical_alias_coordinates=8800-len(plan['owners']),owner_plan_bytes=(directory/'owner_plan.json').stat().st_size,
        batch_count=len(plan['batches']),batch_columns=['batch_id','original_budget','new_owner_coordinates'],
        batch_rows=[[k,v['original_budget'],v['new_owner_coordinates']] for k,v in plan['batches'].items()],
        original_lambda_by_budget=calibration,all_random_weights_preserved=True,cross_budget_aliases=0,
        cross_method_aliases=0,indirect_aliases=0,peer_results_needed_to_compute_own_rows=False,
        all_owner_results_required_for_final_merge=True)
    pilot._write_json(directory/'complete.json',report,limit=32768)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--write',action='store_true');args=parser.parse_args(argv)
    if not args.write:print(json.dumps(dict(state='PREPARED_NOT_EXECUTED',binding=definition())));return 0
    import resource
    import scipy
    node=socket.gethostname().split('.',1)[0];task=os.environ.get('SCHEDULEURM_TASK_ID','')
    if (node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or not re.fullmatch(r't\d+',task)
        or Path.cwd()!=Path(ROOT.as_posix()) or Path(sys.executable).resolve()!=Path(PYTHON.as_posix()).resolve()
        or Path(__file__).resolve()!=Path((SNAPSHOT/(NAME+'.py')).as_posix()).resolve()
        or (sys.version.split()[0],np.__version__,scipy.__version__)!=('3.10.14','2.1.3','1.13.1')
        or any(os.environ.get(k)!='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'))):
        raise RuntimeError('fixed L2 planning node/account/runtime/source differs')
    if json.loads(Path((SNAPSHOT/(NAME+'.json')).as_posix()).read_text(encoding='utf-8'))!=definition():raise RuntimeError('installed plan scope differs')
    _,hard=resource.getrlimit(resource.RLIMIT_AS);resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,hard))
    math=modules(production=True);directory=Path(OUTPUT.as_posix());directory.mkdir(parents=True,exist_ok=False)
    runtime=dict(python=sys.version.split()[0],numpy=np.__version__,scipy=scipy.__version__,virtual_limit_bytes=MEMORY_BYTES,
        imported_sources={k:m.__file__ for k,m in math.items()})
    report=run_plan(task=task,node=node,math=math,runtime=runtime,directory=directory)
    print(json.dumps(dict(state=report['state'],complete=specification()['complete'])));return 0


if __name__=='__main__':raise SystemExit(main())
