"""Compute only each accepted L1 fault-plan block's direct owners.

External aliases remain explicit references. Original normal statistics and
the accepted L1 pilot are never predicted again. Final assembly is separate.
"""
from __future__ import annotations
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
import numpy as np

NAME='stage2_epa_l1_fault_blocks_20261125_r1'
ROOT=PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON=ROOT.parent/'conda_envs/scomp-py310/bin/python'
PANEL_NAME='stage2_epa_persistent_fault_panel_20261125_r2'
PANEL_SOURCE=ROOT/'code_snapshots'/PANEL_NAME/(PANEL_NAME+'.py')
SNAPSHOT=ROOT/'code_snapshots'/NAME
CASE='L1__full_training'
PLAN=ROOT/'data'/PANEL_NAME/CASE/'owner_plan'
OUTPUT=ROOT/'data'/PANEL_NAME/CASE/'blocks'
NODES=tuple('node%03d'%i for i in range(1,7))
BLOCKS=('base',)+tuple('random%02d_%02d'%(n,min(n+10,98)) for n in range(1,99,11))
ACTUAL_OWNER_COUNTS=dict(zip(BLOCKS,(136,746,672,652,658,630,610,586,628,554)))
METHODS=('sample_lmmse','tikhonov');VIEWS=('all_network','fixed_sentinel')
BUDGETS=(2,4,8,11,15,23,32,38,47,53,63)
MEMORY_BYTES=4*1024**3
STATE='L1_FAULT_BLOCK_DIRECT_OWNERS_PUBLISHED_PENDING_PANEL_JOIN'


def specification(block):
    if block not in BLOCKS:raise ValueError('unknown frozen L1 owner block')
    nominal=176 if block=='base' else (880 if block=='random89_98' else 968)
    output=OUTPUT/block
    return dict(block=block,case=CASE,output=output.as_posix(),complete=(output/'complete.json').as_posix(),
        resources=dict(cpu_cores=1,ram_mib=4096,timeout_seconds=14400),
        expected_complete=dict(schema=NAME,state=STATE,case=CASE,block=block,owner_plan_task='t38233',
            nominal_fault_coordinates=nominal,computed_owner_coordinates=ACTUAL_OWNER_COUNTS[block],
            daily_columns=2*ACTUAL_OWNER_COUNTS[block],original_calibration_task='t30696',normal_daily_task='t30919',
            accepted_pilot_task='t38209',accepted_pilot_recomputed=False,normal_prediction_recomputed=False,
            peer_results_read=False,truth_counts_exactly_equal_to_original_daily=True,
            future_read=False,formal_inference_or_selection=False,full_panel_assembled=False))


def definition():
    return dict(schema=NAME,case=CASE,root=ROOT.as_posix(),python=PYTHON.as_posix(),snapshot=SNAPSHOT.as_posix(),
        output=OUTPUT.as_posix(),frozen_panel_source=PANEL_SOURCE.as_posix(),owner_plan=PLAN.as_posix(),
        owner_plan_task='t38233',required_plan_acceptance='main_and_independent_before_any_block_dispatch',
        actual_plan_summary=dict(nominal_coordinates=8800,unique_owner_coordinates=5888,
            accepted_pilot_owner_coordinates=16,new_owner_coordinates=5872,logical_alias_coordinates=2912,
            new_owners_by_block=ACTUAL_OWNER_COUNTS),
        blocks={b:specification(b) for b in BLOCKS},original_budgets=list(BUDGETS),methods=list(METHODS),views=list(VIEWS),
        owner_rule='Only actual accepted plan.blocks[block].owner_keys; no other numerical coordinates',
        alias_rule='Keep every nominal row and its original weight; external owners are references only until final join',
        prior_results='Reuse t38209 owners and t30919 normal daily statistics without recomputing predictions',
        resource_scope=dict(allowed_nodes=list(NODES),blas_threads=1,virtual_limit_bytes=MEMORY_BYTES,
            max_auto_retry=0,result_sync=False),new_environment=False,retraining=False,future_read=False)


def modules(*,production=False):
    if production:
        spec=importlib.util.spec_from_file_location(PANEL_NAME,PANEL_SOURCE.as_posix())
        panel=importlib.util.module_from_spec(spec);sys.modules[spec.name]=panel;spec.loader.exec_module(panel)
    else:
        sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
        panel=importlib.import_module('scripts.revision.'+PANEL_NAME)
    result=panel.modules(production=production);result['panel']=panel
    return result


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


def source_inputs(block,*,math=None):
    specification(block);math=modules() if math is None else math
    sources=math['files'].source_inputs(CASE)
    sources['owner_plan']=dict(path=(PLAN/'owner_plan.json').as_posix(),max_bytes=16777216)
    sources['owner_plan_complete']=dict(path=(PLAN/'complete.json').as_posix(),max_bytes=32768)
    sources['frozen_panel_source']=dict(path=PANEL_SOURCE.as_posix(),max_bytes=32768)
    sources['calibration_complete']=dict(path=math['pilot'].CALIBRATION.as_posix(),max_bytes=32768)
    sources['normal_complete']=dict(path=(math['pilot'].NORMAL/'complete.json').as_posix(),max_bytes=32768)
    for key in ('model_sse','matched_reference_sse','valid_count','day_start_us'):
        sources['normal_'+key]=dict(path=(math['pilot'].NORMAL/(key+'.npy')).as_posix(),max_bytes=300000)
    return sources


def bind_plan(block,binding,plan,complete):
    spec=specification(block)
    if (complete.get('schema'),complete.get('scheduler_task_id'),complete.get('case'),complete.get('state'),
        complete.get('nominal_fault_coordinates'),complete.get('all_random_weights_preserved'),complete.get('validation_payload_read')) != (
        PANEL_NAME,'t38233',CASE,'L1_TRAINING_ID_FAULT_OWNERSHIP_PLAN_PUBLISHED_NOT_SCORED',8800,True,False):
        raise ValueError('original accepted ownership-plan summary differs')
    if (plan.get('schema'),plan.get('case'),plan.get('all_random_replicates_retained'),plan.get('future_read'))!=(PANEL_NAME,CASE,99,False):
        raise ValueError('original ownership-plan payload differs')
    if (plan['physical_ids']!=binding.physical_ids.tolist() or plan['complete_training_ranking']!=binding.complete_ranking.tolist()
        or plan['fixed_sentinel_rows']!=binding.sentinel_rows.tolist()):raise ValueError('plan versus original training axes differ')
    part=plan['blocks'][block];selected=[r for r in plan['ledger'] if r['block']==block]
    if (len(selected)!=spec['expected_complete']['nominal_fault_coordinates'] or
        [r['coordinate_key'] for r in selected]!=part['nominal_coordinate_keys'] or
        len(part['owner_keys'])!=part['new_owner_coordinates'] or
        complete['blocks'][block]['new_owner_coordinates']!=part['new_owner_coordinates']):
        raise ValueError('actual owner block coverage differs')
    owners=[plan['owners'][key] for key in part['owner_keys']]
    if len({o['owner_key'] for o in owners})!=len(owners):raise ValueError('duplicate block owner')
    for own in owners:
        if (own['case']!=CASE or own['owner_block']!=block or own['source_directory']!=spec['output']
            or own['original_budget'] not in BUDGETS or own['method'] not in METHODS):raise ValueError('owner belongs to another scope')
        failed=np.asarray(own['failed_rows'],dtype=np.int64)
        if (len(set(failed.tolist()))!=len(failed) or sorted(binding.physical_ids[failed].tolist())!=own['failed_physical_ids']
            or not set(failed).issubset(binding.complete_ranking[:own['original_budget']])):
            raise ValueError('actual failed physical IDs versus retained prefix differ')
    for row in selected:
        own=plan['owners'][row['owner_key']]
        if (own['case'],own['original_budget'],own['method'])!=(CASE,row['original_budget'],row['method']):
            raise ValueError('cross-budget/decoder alias')
        if row['weight_numerator']!=1 or row['weight_denominator']!=(99 if row['family']=='random' else 1):
            raise ValueError('original nominal random weight differs')
    return owners,selected


def bind_references(calibration,normal,math):
    pilot=math['pilot'];service=math['service']
    # This existing function binds the original source identities and k63 columns.
    pilot.bind_reference_metadata(calibration,normal,service)
    lambdas={r['budget']:r['selected_lambda'] for r in calibration['selected_lambda_by_budget']}
    if len(lambdas)!=len(calibration['selected_lambda_by_budget']) or lambdas!=service.SELECTED_LAMBDAS[CASE]:
        raise ValueError('original complete L1 nominal-budget lambda mapping differs')
    columns={}
    for budget in BUDGETS:
        for method in METHODS:
            for view in VIEWS:
                found=[r for r in normal['ledger_rows'] if r[:4]==[CASE,method,budget,view]]
                if len(found)!=1 or found[0][4]!='available' or type(found[0][5]) is not int:
                    raise ValueError('original normal daily coordinate absent')
                columns[(budget,method,view)]=found[0][5]
    if len(set(columns.values()))!=44:raise ValueError('original normal columns not unique')
    return columns


def evaluate_owners(loaded,owners,normal_arrays,normal_columns,truth_loader,math):
    values=[];columns=[];records=[];points={};truth=None
    for own in owners:
        budget=own['original_budget'];method=own['method'];key=own['owner_key']
        available=math['fault'].persistent_input_availability(loaded.raw_mask,own['failed_rows'])
        retained=math['service'].retain_inputs(loaded.binding,sensor_budget=budget,model_input_z=loaded.model_input_z,
            raw_mask=available,physical_ids=loaded.physical_ids,timestamps_us=loaded.timestamps_us)
        predicted=math['service'].predict_retained(loaded.binding,retained,method=method)
        prefix=loaded.binding.complete_ranking[:budget]
        if not np.array_equal(predicted.selected_observation_mask,available[:,prefix]):raise ValueError('failed input mask differs')
        if truth is None:truth=truth_loader()
        survivors=np.asarray([r for r in prefix if r not in set(own['failed_rows'])],dtype=np.int64)
        daily,totals,point=math['pilot'].score_fault(loaded,predicted.prediction_original,truth,survivors,math)
        diagnostics={k:v for k,v in predicted.diagnostics.items() if k!='blocks'}
        if 'blocks' in predicted.diagnostics:diagnostics['block_count']=len(predicted.diagnostics['blocks'])
        point['numerical_diagnostics']=predicted.diagnostics;points[key]=point
        start=len(columns)
        for j,view in enumerate(VIEWS):
            normalcol=normal_columns[(budget,method,view)]
            if not np.array_equal(daily['valid_count'][:,j],normal_arrays['valid_count'][:,normalcol]):
                raise ValueError('fault changed original L1 daily truth counts')
            columns.append(dict(column=len(columns),owner_key=key,case=CASE,original_budget=budget,method=method,
                view=view,normal_daily_column=normalcol))
            values.append({k:v[:,j] for k,v in daily.items()})
        records.append(dict(owner_key=key,original_budget=budget,method=method,failed_count=len(own['failed_rows']),
            daily_columns=[start,start+1],totals=totals,diagnostics=diagnostics))
    arrays={k:np.column_stack([v[k] for v in values]) if values else np.empty((365,0),dtype=np.int64 if k=='valid_count' else np.float64)
        for k in ('model_sse','matched_reference_sse','valid_count')}
    normal_sse=np.column_stack([normal_arrays['model_sse'][:,r['normal_daily_column']] for r in columns]) if columns else np.empty((365,0))
    arrays['fault_minus_normal_sse']=arrays['model_sse']-normal_sse
    arrays['day_start_us']=normal_arrays['day_start_us'].copy()
    return arrays,columns,records,points


def compact_statistics(records):
    result=[]
    for budget in BUDGETS:
        for method in METHODS:
            rows=[r for r in records if (r['original_budget'],r['method'])==(budget,method)]
            if not rows:continue
            views={v:dict(valid_count_values=sorted({r['totals'][v]['valid_count'] for r in rows}),
                minimum_model_rmse=min(r['totals'][v]['rmse_original'] for r in rows),
                maximum_model_rmse=max(r['totals'][v]['rmse_original'] for r in rows)) for v in VIEWS}
            numeric={}
            for key in ('maximum_normalized_backward_error','maximum_conservative_forward_error_bound','maximum_solve_backward_error'):
                values=[r['diagnostics'][key] for r in rows if key in r['diagnostics']]
                if values:numeric[key]=max(values)
            result.append(dict(original_budget=budget,method=method,computed_owners=len(rows),views=views,numerical_maxima=numeric))
    return result


def run(*,block,task,node,math,runtime,directory):
    import resource
    started=time.monotonic();sources=source_inputs(block,math=math);pilot=math['pilot']
    complete=pilot.read_json(sources['owner_plan_complete']['path'])
    plan=pilot.read_json(sources['owner_plan']['path'],limit=16777216)
    normal=pilot.read_json(sources['normal_complete']['path'])
    normal_columns=bind_references(pilot.read_json(sources['calibration_complete']['path']),normal,math)
    normal_arrays={}
    for key in ('model_sse','matched_reference_sse','valid_count','day_start_us'):
        path=Path(sources['normal_'+key]['path'])
        if path.stat().st_size>300000:raise ValueError('original normal daily input exceeds bound')
        array=np.load(path,mmap_mode='r',allow_pickle=False);decl=normal['artifacts'][path.name]
        if list(array.shape)!=decl['shape'] or str(array.dtype)!=decl['dtype']:raise ValueError('normal daily artifact differs')
        normal_arrays[key]=array
    if normal_arrays['model_sse'].shape!=(365,88) or not np.array_equal(normal_arrays['day_start_us'],math['daily'].DAY_START_US):
        raise ValueError('original normal daily calendar differs')
    loaded=math['files'].load_case(CASE);owners,ledger=bind_plan(block,loaded.binding,plan,complete)
    # External aliases are metadata only. They are never opened here.
    manifest=dict(schema=NAME,block=block,owner_plan_task='t38233',owners=owners,nominal_ledger=ledger,
        external_owner_references={r['owner_key']:plan['owners'][r['owner_key']] for r in ledger
            if plan['owners'][r['owner_key']]['owner_block']!=block},future_read=False)
    pilot._write_json(directory/'block_manifest.json',manifest)
    def truth_loader():return math['files']._array(loaded.sources,'raw_truth',loaded.raw_truth_record,
        'validation_pm25.npy',(8760,76),'float64')
    arrays,columns,records,points=evaluate_owners(loaded,owners,normal_arrays,normal_columns,truth_loader,math)
    artifacts={}
    for key,array in arrays.items():
        with (directory/(key+'.npy')).open('xb') as stream:np.save(stream,array,allow_pickle=False)
        artifacts[key+'.npy']=dict(shape=list(array.shape),dtype=str(array.dtype))
    for name,value in (('columns',columns),('owner_records',records),('point_scores',points)):
        pilot._write_json(directory/(name+'.json'),value)
    report=dict(specification(block)['expected_complete'],scheduler_task_id=task,node=node,uid=1004,gid=1008,
        runtime=runtime,computed_owner_coordinates=len(records),daily_columns=len(columns),
        within_block_alias_coordinates=sum(r['owner_key']!=r['coordinate_key'] and r['owner_key'] in plan['blocks'][block]['owner_keys'] for r in ledger),
        external_alias_coordinates=sum(plan['owners'][r['owner_key']]['owner_block']!=block for r in ledger),
        referenced_owner_blocks=plan['blocks'][block]['referenced_owner_blocks'],
        original_random_weights_preserved=True,artifacts=artifacts,by_budget_method=compact_statistics(records),
        elapsed_seconds=time.monotonic()-started,worker_peak_rss_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    if len(records)!=complete['blocks'][block]['new_owner_coordinates'] or len(columns)!=2*len(records):
        raise ValueError('computed owner coverage differs from original complete plan')
    pilot._write_json(directory/'complete.json',report,limit=32768)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--block',choices=BLOCKS,required=True)
    parser.add_argument('--write',action='store_true');args=parser.parse_args(argv);spec=specification(args.block)
    if not args.write:
        print(json.dumps(dict(state='PREPARED_NOT_EXECUTED',definition=definition(),specification=spec)));return 0
    import resource
    node=socket.gethostname().split('.',1)[0];task=os.environ.get('SCHEDULEURM_TASK_ID','')
    if (node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or not re.fullmatch(r't\d+',task)
        or Path.cwd()!=Path(ROOT.as_posix()) or Path(sys.executable).resolve()!=Path(PYTHON.as_posix()).resolve()
        or Path(__file__).resolve()!=Path((SNAPSHOT/(NAME+'.py')).as_posix()).resolve()
        or any(os.environ.get(k)!='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'))):
        raise RuntimeError('new L1 owner worker/node/account/runtime differs')
    if json.loads(Path((SNAPSHOT/(NAME+'.json')).as_posix()).read_text(encoding='utf-8'))!=definition():
        raise RuntimeError('installed owner-block definition differs')
    _,hard=resource.getrlimit(resource.RLIMIT_AS);resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,hard))
    math=modules(production=True)
    import scipy
    if (sys.version.split()[0],np.__version__,scipy.__version__)!=('3.10.14','2.1.3','1.13.1'):raise RuntimeError('accepted runtime differs')
    directory=Path(spec['output']);directory.mkdir(parents=True,exist_ok=False)
    runtime=dict(python=sys.version.split()[0],numpy=np.__version__,scipy=scipy.__version__,virtual_limit_bytes=MEMORY_BYTES,
        imported_sources={k:m.__file__ for k,m in math.items()})
    report=run(block=args.block,task=task,node=node,math=math,runtime=runtime,directory=directory)
    print(json.dumps(dict(state=report['state'],block=args.block,complete=spec['complete'])));return 0


if __name__=='__main__':raise SystemExit(main())
