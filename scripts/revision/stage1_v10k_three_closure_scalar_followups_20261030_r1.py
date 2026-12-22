"""Three new scalar matches; no accepted solve, residual or old match is repeated."""
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME='stage1_v10k_three_closure_scalar_followups_20261030_r1'
ROOT=PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
PYTHON=PurePosixPath('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
SNAPSHOT=ROOT/'code_snapshots'/NAME
BINDING=SNAPSHOT/(NAME+'.json')
ORIGINAL=ROOT/'code_snapshots/stage1_v10k_parent_reconciliation_scheduleurm_20261020_r1/stage1_v10k_postpilot_parent_comparison_20261007.py'
TREE=ROOT/'code_snapshots/stage1_v10k_seq17_replacement_tree_scalar_20261020_r3/stage1_v10k_seq17_replacement_tree_scalar_20261020_r3.py'
NODES=('node002','node003','node006');MEMORY_BYTES=1024**3
CHILD_REVIEW='logs/stage1_v10k_three_closure_terminal_independent_acceptance_20261030_r1.json'
CASES={
 'seq14_midpoint':dict(sequence=14,role='ACCEPTED_LOWER_TO_FAILED_PARENT_LEFT',split=.91875,
  accepted=dict(task_id='t23093',run_id='seq14_lower1_verifiedfirst_09125000_09187500_r3_scheduleurm_20261030T010959Z',
   prefix='all4_w10_09125000_09187500_recert_r3',interval=[.9125,.91875],observed_count=81,
   eigenvalue_min=.9125815357579145,eigenvalue_max=.9187147461382162,maximum_relative_residual=2.732336324925849e-8),
  failed=dict(task_id='t21124',run_id='seq14_right_verifiedfirst_09125000_09250000_r2_scheduleurm_20261028T005350Z',
   prefix='all4_w10_09125000_09250000_recert_r2',interval=[.9125,.925],observed_diagnostic_count=168,
   maximum_relative_residual=3.5605861753788846e-7,scientific_acceptance=False)),
 'seq16_midpoint':dict(sequence=16,role='ACCEPTED_LOWER_TO_FAILED_PARENT_LEFT',split=.81875,
  accepted=dict(task_id='t23094',run_id='seq16_lower1_verifiedfirst_08125000_08187500_r3_scheduleurm_20261030T011105Z',
   prefix='all4_w10_08125000_08187500_recert_r3',interval=[.8125,.81875],observed_count=52,
   eigenvalue_min=.8125130368028842,eigenvalue_max=.8186896581516241,maximum_relative_residual=1.7618292724909652e-9),
  failed=dict(task_id='t21125',run_id='seq16_right_verifiedfirst_08125000_08250000_r2_scheduleurm_20261028T005446Z',
   prefix='all4_w10_08125000_08250000_recert_r2',interval=[.8125,.825],observed_diagnostic_count=104,
   maximum_relative_residual=1.4057788950456582e-7,scientific_acceptance=False)),
 'seq18_inner_upper_match':dict(sequence=18,role='ACCEPTED_UPPER_TO_FAILED_PARENT_RIGHT_REUSE_LOWER_MATCH',split=.971875,
  accepted=dict(task_id='t23092',run_id='seq18_upper2_verifiedfirst_09718750_09750000_r3_scheduleurm_20261030T010810Z',
   prefix='all4_w10_09718750_09750000_recert_r3',interval=[.971875,.975],observed_count=62,
   eigenvalue_min=.9718950808123351,eigenvalue_max=.974953950051338,maximum_relative_residual=4.234822311114096e-9),
  failed=dict(task_id='t19717',run_id='seq18_upper1_verifiedfirst_09687500_09750000_r2_scheduleurm_20261025T073814Z',
   prefix='all4_w10_09687500_09750000_recert_r2',interval=[.96875,.975],observed_diagnostic_count=124,
   maximum_relative_residual=3.486538022683295e-7,scientific_acceptance=False),
  settled_lower=dict(task_id='t21122',interval=[.96875,.971875],observed_count=62,eigenvalue_max=.9718305147260997,
   comparison_task_id='t22204',spectral_match_max_abs=7.313527561336741e-11,modal_match_max_abs=4.2845899761445594e-7,
   failed_parent_left_neighbor=.9718305147258891,failed_parent_right_neighbor=.9718950808123351,
   main='logs/stage1_v10k_seq18_midpoint2_main_scalar_acceptance_20261029_r1.json',
   independent='logs/stage1_v10k_seq18_midpoint2_independent_scalar_acceptance_20261029_r1.json'))}


def output(key):return ROOT/'logs'/(NAME+'__'+key)


def files(key):
    row=CASES[key]
    accepted=ROOT/'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2'/row['accepted']['prefix']
    failed=ROOT/'.scheduleurm_runs/stage1_v10k'/row['failed']['run_id']/'staging'/row['failed']['prefix']
    return {role+'_'+kind:dict(path=str(prefix)+'.'+kind,max_bytes=65536 if kind=='json' else 262144)
        for role,prefix in (('accepted',accepted),('failed',failed)) for kind in ('json','npz')}


def load_source(name,path):
    spec=importlib.util.spec_from_file_location(name,Path(path));module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module);return module


def validate_binding(binding,original):
    original.same(binding,dict(schema=NAME,root=str(ROOT),cases=CASES,child_independent_acceptance=CHILD_REVIEW),'three new scalar target identities')
    original.require(binding['runtime']==dict(python_executable=str(PYTHON),python_version='3.10.14',numpy_version='2.1.3'),'retained scalar runtime differs')
    original.require(binding['common_identity']==dict(original.IDENTITY,tol=1e-9),'unchanged scientific identity differs')
    original.require(binding['rules']==dict(boundary_exclusion=1e-8,spectral_atol=1e-8,modal_atol=1e-6,residual_gate_unchanged_not_recomputed=1e-7),'unchanged comparison rules differ')
    original.require(binding['helpers']==dict(comparator=str(ORIGINAL),tree=str(TREE),tree_recorded_bytes=18217),'retained pure source bindings differ')
    original.require(binding['files']=={key:files(key) for key in CASES},'only exact twelve scalar files are allowed')
    original.close(float(binding['parseval_total_energy']),original.PARSEVAL_TOTAL,'Parseval total',1e-9)


def read_sources(key,binding,*,original,tree,read=None):
    read=tree.read_small if read is None else read;row=CASES[key];arrays,summaries={},{}
    for role in ('accepted','failed'):
        item=row[role];summary=json.loads(read(binding['files'][key][role+'_json']))
        original.same(summary,dict(binding['common_identity'],interval=item['interval'],
            status='complete' if role=='accepted' else 'quality_gate_failed',max_relative_residual_allowed=1e-7,
            n_eigenpairs=item['observed_count' if role=='accepted' else 'observed_diagnostic_count'],
            relative_residual_max=item['maximum_relative_residual']),role+' retained scalar identity')
        if role=='accepted':original.same(summary,dict(eigenvalue_min=item['eigenvalue_min'],eigenvalue_max=item['eigenvalue_max']),'accepted scalar endpoints')
        original.close(original.scalar(summary,'parseval_total_energy'),original.PARSEVAL_TOTAL,'Parseval total',1e-9)
        scalar=tree.scalar_arrays(read(binding['files'][key][role+'_npz']),value_key='eigenvalues',energy_key='modal_energy',np=original.np)
        arrays[role]=tree.check_arrays(*scalar,summary,item['interval'],original=original,count=None)
        summaries[role]=summary
    return arrays,summaries


def compare(key,arrays,summaries,*,original,tree):
    np=original.np;row=CASES[key];av,ae=arrays['accepted'];pv,pe=arrays['failed'];start,end=row['failed']['interval'];cut=row['split']
    lower=row['role']=='ACCEPTED_LOWER_TO_FAILED_PARENT_LEFT'
    subset=(pv>start)&(pv<cut) if lower else (pv>cut)&(pv<end)
    match=tree.mode_match(av,ae,pv[subset],pe[subset],original=original)
    left_values,right_values=pv[pv<cut],pv[pv>cut]
    left=float(left_values[-1]) if len(left_values) else None;right=float(right_values[0]) if len(right_values) else None
    near_cut=int(np.count_nonzero(np.abs(pv-cut)<=original.BOUNDARY_ATOL))
    near_start=int(np.count_nonzero(np.abs(pv-start)<=original.BOUNDARY_ATOL))
    accepted_left=float(av[-1]) if lower else row['settled_lower']['eigenvalue_max']
    accepted_right=right if lower else float(av[0])
    geometry=bool(left is not None and right is not None and near_cut==near_start==0
        and accepted_left<cut-original.BOUNDARY_ATOL and accepted_right>cut+original.BOUNDARY_ATOL
        and left<cut-original.BOUNDARY_ATOL and right>cut+original.BOUNDARY_ATOL)
    reused=None
    if not lower:
        settled=row['settled_lower']
        reused=dict(task_id=settled['comparison_task_id'],accepted_lower_task=settled['task_id'],recomputed=False,
            spectral_match_max_abs=settled['spectral_match_max_abs'],modal_match_max_abs=settled['modal_match_max_abs'])
        geometry=bool(geometry and left==settled['failed_parent_left_neighbor'] and right==settled['failed_parent_right_neighbor'])
    passed=bool(match['comparison_passed'] and geometry)
    return dict(comparison_passed=passed,disposition='NEW_SCALAR_MATCH_PASS_PENDING_INDEPENDENT_ACCEPTANCE' if passed else 'SCALAR_OR_BOUNDARY_DISAGREEMENT_HOLD',
        new_per_mode_comparisons=1,accepted_to_failed_subset=match,reused_lower_comparison=reused,
        boundary=dict(value=cut,boundary_exclusion=original.BOUNDARY_ATOL,accepted_left_max=accepted_left,accepted_right_min=accepted_right,
            failed_parent_left_neighbor=left,failed_parent_right_neighbor=right,actual_shared_gap=None if accepted_right is None else float(accepted_right-accepted_left),
            near_start_count=near_start,near_midpoint_count=near_cut,geometry_passed=geometry),
        diagnostic_partition=dict(observed_failed_count=len(pv),left_subset_count=len(left_values),right_subset_count=len(right_values),
            failed_parent_residual_max=summaries['failed']['relative_residual_max'],counts_are_completeness_witnesses=False),
        new_upper_boundary_numerically_eligible=passed if lower else False,new_upper_expected_count=None,
        new_upper_ready_or_submitted=False,accepted_inner_subtree_scalar_consistency_passed=passed if not lower else False,
        accepted_inner_subtree_tasks=None if lower else ['t21122','t23092'],
        full_outer_parent_reconciliation_pending=True,failed_parent_accepted=False,full_stage1_or_energy_promoted=False)


def write_new(path,value):
    body=(json.dumps(value,sort_keys=True,allow_nan=False)+'\n').encode()
    if len(body)>16384:raise RuntimeError('small new scalar report exceeds16KiB')
    with path.open('xb') as stream:stream.write(body)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--case',choices=tuple(CASES),required=True);parser.add_argument('--write',action='store_true');args=parser.parse_args(argv)
    if not args.write:print(json.dumps(dict(state='THREE_NEW_SCALAR_FOLLOWUPS_NOT_EXECUTED',case=args.case)));return 0
    node,task=socket.gethostname().split('.',1)[0],os.environ.get('SCHEDULEURM_TASK_ID','')
    if (node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or re.fullmatch(r't\d+',task) is None
            or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN') or Path.cwd().resolve()!=Path(ROOT).resolve()
            or Path(sys.executable).resolve()!=Path(PYTHON).resolve() or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+'.py')).resolve()
            or any(os.environ.get(k)!='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'))):
        raise RuntimeError('fixed compute-node/one-shot Scheduleurm scalar context required')
    memory=next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'));affinity=len(os.sched_getaffinity(0))
    if memory<1048576 or affinity<1:raise RuntimeError('one CPU/1GiB live scalar resources required')
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,MEMORY_BYTES))
    original=load_source('retained_parent_scalar_contract',ORIGINAL);tree=load_source('retained_parent_scalar_helpers',TREE)
    if (sys.version.split()[0],original.np.__version__)!=('3.10.14','2.1.3'):raise RuntimeError('retained scalar runtime differs')
    binding=json.loads(tree.read_small(dict(path=str(BINDING),max_bytes=65536)));validate_binding(binding,original)
    target=Path(output(args.case));target.mkdir();row=CASES[args.case]
    identity=dict(schema=NAME,case=args.case,sequence=row['sequence'],scheduler_task_id=task,node=node,uid=1004,gid=1008,
        accepted=row['accepted'],failed_diagnostic_parent=row['failed'],split=row['split'],original_sources=binding['helpers'],
        runtime=dict(python=sys.version.split()[0],numpy=original.np.__version__),
        start_resources=dict(cpu=1,affinity_cpu_count=affinity,mem_available_kib=memory,virtual_limit_bytes=MEMORY_BYTES))
    write_new(target/'intent.json',dict(identity,state='CONSUMED_BEFORE_ONE_NEW_SCALAR_COMPARISON'))
    arrays,summaries=read_sources(args.case,binding,original=original,tree=tree);comparison=compare(args.case,arrays,summaries,original=original,tree=tree)
    report=dict(identity,state='THREE_CLOSURE_SCALAR_FOLLOWUP_FINISHED',comparison=comparison,comparison_passed=comparison['comparison_passed'],
        original_scalar_files=binding['files'][args.case],scalar_fields_read=['eigenvalues','modal_energy'],arrays_returned_to_local=False,
        residual_validator_eigensolver_or_accepted_leaf_revalidation=False,settled_comparisons_recomputed=False,new_hashes_computed=False,
        other_case_arrays_read=False,independent_completeness_witness=False,scientific_acceptance=False,
        exit_zero_means_comparison_executed_not_scientific_agreement=True)
    write_new(target/'complete.json',report);print(json.dumps(report,sort_keys=True,allow_nan=False),flush=True);return 0

if __name__=='__main__':raise SystemExit(main())
