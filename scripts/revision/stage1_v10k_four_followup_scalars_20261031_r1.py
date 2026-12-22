"""Four missing scalar/tree/diagnostic actions; no accepted solve is repeated."""
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME='stage1_v10k_four_followup_scalars_20261031_r1'
ROOT=PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
PYTHON=PurePosixPath('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
SNAPSHOT=ROOT/'code_snapshots'/NAME;BINDING=SNAPSHOT/(NAME+'.json')
ORIGINAL=ROOT/'code_snapshots/stage1_v10k_parent_reconciliation_scheduleurm_20261020_r1/stage1_v10k_postpilot_parent_comparison_20261007.py'
TREE=ROOT/'code_snapshots/stage1_v10k_seq17_replacement_tree_scalar_20261020_r3/stage1_v10k_seq17_replacement_tree_scalar_20261020_r3.py'
NODES=('node002','node003','node006');MEMORY_BYTES=1024**3


def accepted(task,prefix,interval,count,lo,hi,residual):
    return dict(kind='accepted',task_id=task,prefix=prefix,interval=interval,observed_count=count,
        eigenvalue_min=lo,eigenvalue_max=hi,relative_residual_max=residual)


SOURCES={
 'lower16':accepted('t23094','all4_w10_08125000_08187500_recert_r3',[.8125,.81875],52,.8125130368028842,.8186896581516241,1.7618292724909652e-9),
 'upper16':accepted('t23168','all4_w10_08187500_08250000_recert_r3',[.81875,.825],52,.8188273473922231,.8249588909463669,7.052307510802371e-8),
 'lower18':accepted('t21122','all4_w10_09687500_09718750_recert_r2',[.96875,.971875],62,.9687598662660625,.9718305147260997,1.1013422844820273e-8),
 'upper18':accepted('t23092','all4_w10_09718750_09750000_recert_r3',[.971875,.975],62,.9718950808123351,.974953950051338,4.234822311114096e-9),
 'lower20':accepted('t23150','all4_w10_10062500_10093750_recert_r3',[1.00625,1.009375],95,1.0062685238093287,1.009332228729279,1.455311877147041e-9),
 'lower14':accepted('t23093','all4_w10_09125000_09187500_recert_r3',[.9125,.91875],81,.9125815357579145,.9187147461382162,2.732336324925849e-8),
 'failed16':dict(kind='failed',task_id='t21125',prefix='all4_w10_08125000_08250000_recert_r2',interval=[.8125,.825],observed_diagnostic_count=104,
   relative_residual_max=1.4057788950456582e-7,run_id='seq16_right_verifiedfirst_08125000_08250000_r2_scheduleurm_20261028T005446Z'),
 'failed20':dict(kind='failed',task_id='t22203',prefix='all4_w10_10062500_10125000_recert_r2',interval=[1.00625,1.0125],observed_diagnostic_count=190,
   relative_residual_max=1.1981402390501624e-7,run_id='seq20_right_verifiedfirst_10062500_10125000_r2_scheduleurm_20261029T020009Z'),
 'failed14':dict(kind='failed',task_id='t21124',prefix='all4_w10_09125000_09250000_recert_r2',interval=[.9125,.925],observed_diagnostic_count=168,
   relative_residual_max=3.5605861753788846e-7,run_id='seq14_right_verifiedfirst_09125000_09250000_r2_scheduleurm_20261028T005350Z'),
 'history16':dict(kind='historical',prefix='all4_w10_080_0825',interval=[.8,.825]),
 'history18':dict(kind='historical',prefix='all4_w10_0950_0975',interval=[.95,.975])}
CASES={'seq16_tree':('lower16','upper16','failed16','history16'),
       'seq18_outer':('lower18','upper18','history18'),
       'seq20_midpoint':('lower20','failed20'),
       'seq14_modal_diagnostic':('lower14','failed14')}
SETTLED={
 'seq16_inner_lower':dict(task_id='t23152',spectral=6.974487654076711e-11,modal=4.939235667134056e-7),
 'seq16_outer_lower':dict(task_id='t19723',spectral=7.031586424233183e-11,modal=4.0146920032846367e-7,left_max=.8123392420851485),
 'seq18_inner':dict(task_id='t23153',lower_task='t22204',boundary=.971875,
   accepted_left_max=.9718305147260997,accepted_right_min=.9718950808123351,passed=True),
 'seq18_middle':dict(task_id='t19682',spectral=2.368242268957488e-10,modal=3.043289604764965e-7,left_max=.9686627669865958),
 'seq18_left_tree':dict(task_id='t13261',interval=[.95,.9625],observed_count=219),
 'seq14_adverse':dict(task_id='t23151',spectral=2.2013679767951544e-10,modal=1.6428476135033065e-6,release_hold=True)}


def output(case):return ROOT/'logs'/(NAME+'__'+case)


def source_files(case):
    result={}
    for role in CASES[case]:
        item=SOURCES[role];kind=item['kind']
        if kind=='failed':prefix=ROOT/'.scheduleurm_runs/stage1_v10k'/item['run_id']/'staging'/item['prefix']
        else:prefix=ROOT/'figures/revision/stage1_parseval_v2/tamu_resolution_20260714'/('v10k_slepc_slices' if kind=='historical' else 'v10k_slepc_slices_r2')/item['prefix']
        for ext in ('json','npz'):result[role+'_'+ext]=dict(path=str(prefix)+'.'+ext,max_bytes=65536 if ext=='json' else 262144)
    return result


def load_source(name,path):
    spec=importlib.util.spec_from_file_location(name,Path(path));module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def validate_binding(binding,original):
    original.same(binding,dict(schema=NAME,root=str(ROOT),sources=SOURCES,cases={k:list(v) for k,v in CASES.items()},settled=SETTLED,
        files={k:source_files(k) for k in CASES}), 'fixed four missing scientific actions')
    original.require(binding['common_identity']==dict(original.IDENTITY,tol=1e-9),'unchanged operator identity differs')
    original.require(binding['rules']==dict(boundary_exclusion=1e-8,spectral_atol=1e-8,modal_atol=1e-6,residual_gate_unchanged_not_recomputed=1e-7),'unchanged scalar rules differ')
    original.require(binding['runtime']==dict(python_executable=str(PYTHON),python_version='3.10.14',numpy_version='2.1.3'),'original scalar runtime differs')
    original.require(binding['helpers']==dict(comparator=str(ORIGINAL),tree=str(TREE),tree_recorded_bytes=18217),'recorded pure helpers differ')


def read_case(case,binding,*,original,tree,read=None):
    read=tree.read_small if read is None else read;arrays,summaries={},{}
    for role in CASES[case]:
        item=SOURCES[role];summary=json.loads(read(binding['files'][case][role+'_json']))
        original.same(summary,dict(binding['common_identity'],interval=item['interval']),role+' scientific source')
        if item['kind']!='historical':
            original.same(summary,dict(status='complete' if item['kind']=='accepted' else 'quality_gate_failed',
                n_eigenpairs=item['observed_count' if item['kind']=='accepted' else 'observed_diagnostic_count'],
                relative_residual_max=item['relative_residual_max'],max_relative_residual_allowed=1e-7),role+' retained scalar identity')
        if item['kind']=='accepted':original.same(summary,dict(eigenvalue_min=item['eigenvalue_min'],eigenvalue_max=item['eigenvalue_max']),role+' accepted endpoints')
        original.close(original.scalar(summary,'parseval_total_energy'),original.PARSEVAL_TOTAL,'original Parseval total',1e-9)
        scalar=tree.scalar_arrays(read(binding['files'][case][role+'_npz']),value_key='eigenvalues',energy_key='modal_energy',np=original.np)
        arrays[role]=tree.check_arrays(*scalar,summary,item['interval'],original=original,count=None);summaries[role]=summary
    return arrays,summaries


def geometry(left_max,right_min,cut,reference,*,original):
    near=int(original.np.count_nonzero(original.np.abs(reference-cut)<=original.BOUNDARY_ATOL))
    return dict(boundary=cut,accepted_left_max=float(left_max),accepted_right_min=None if right_min is None else float(right_min),
        actual_shared_gap=None if right_min is None else float(right_min-left_max),near_boundary_count=near,
        passed=bool(right_min is not None and near==0 and left_max<cut-original.BOUNDARY_ATOL and right_min>cut+original.BOUNDARY_ATOL))


def seq16_tree(arrays,*,original,tree):
    np=original.np;lv,le=arrays['lower16'];uv,ue=arrays['upper16'];fv,fe=arrays['failed16'];pv,pe=arrays['history16']
    values,energy=np.r_[lv,uv],np.r_[le,ue]
    upper=tree.mode_match(uv,ue,fv[fv>.81875],fe[fv>.81875],original=original)
    subset=(pv>.8125)&(pv<.825);outer=tree.mode_match(values,energy,pv[subset],pe[subset],original=original)
    inner_geometry=geometry(lv[-1],uv[0],.81875,fv,original=original)
    outer_geometry=geometry(SETTLED['seq16_outer_lower']['left_max'],lv[0],.8125,pv,original=original)
    passed=bool(upper['comparison_passed'] and outer['comparison_passed'] and inner_geometry['passed'] and outer_geometry['passed'] and np.all(np.diff(values)>0))
    return dict(kind='TWO_NEW_REPLACEMENT_TREE_MATCHES',comparison_passed=passed,new_per_mode_comparisons=2,
        new_upper_to_failed_right=upper,new_accepted_union_to_historical_right=outer,
        inner_boundary=inner_geometry,outer_boundary=outer_geometry,reused_settled=['t23152','t19723'],settled_matches_recomputed=False,
        accepted_leaf_tasks=['t23094','t23168'],observed_union_count=len(values),independent_completeness_witness=False,
        failed_or_historical_parent_accepted=False,full_stage1_or_energy_promoted=False)


def seq18_outer(arrays,*,original,tree):
    np=original.np;lv,le=arrays['lower18'];uv,ue=arrays['upper18'];pv,pe=arrays['history18']
    values,energy=np.r_[lv,uv],np.r_[le,ue];subset=(pv>.96875)&(pv<.975)
    match=tree.mode_match(values,energy,pv[subset],pe[subset],original=original)
    join=geometry(SETTLED['seq18_middle']['left_max'],lv[0],.96875,pv,original=original)
    inner=dict(SETTLED['seq18_inner'],recomputed=False)
    passed=bool(match['comparison_passed'] and join['passed'] and inner['passed'] and np.all(np.diff(values)>0))
    return dict(kind='ONE_NEW_INNER_UNION_TO_HISTORICAL_RIGHT_MATCH',comparison_passed=passed,new_per_mode_comparisons=1,
        new_inner_union_to_historical_right=match,middle_join=join,inner_join=inner,
        reused_settled=['t19682','t13261','t23153','t22204'],settled_matches_recomputed=False,
        extra_t13492_reference_read=False,older_119_or_219_leaf_arrays_read=False,observed_inner_union_count=len(values),
        historical_parent_accepted=False,independent_completeness_witness=False,full_stage1_or_energy_promoted=False)


def seq20_midpoint(arrays,*,original,tree):
    np=original.np;lv,le=arrays['lower20'];pv,pe=arrays['failed20'];cut=1.009375;left=pv<cut;right=pv>cut
    match=tree.mode_match(lv,le,pv[left],pe[left],original=original)
    right_min=float(pv[right][0]) if np.any(right) else None
    boundary=geometry(lv[-1],right_min,cut,pv,original=original)
    passed=bool(match['comparison_passed'] and boundary['passed'])
    return dict(kind='NEW_LOWER_MATCH_AND_REAL_MIDPOINT',comparison_passed=passed,new_per_mode_comparisons=1,
        lower_to_failed_left=match,boundary=boundary,failed_parent_left_neighbor=float(pv[left][-1]) if np.any(left) else None,
        observed_diagnostic_partition=[len(pv),int(np.count_nonzero(left)),int(np.count_nonzero(right))],
        next_upper_interval=[cut,1.0125],upper_expected_count=None,upper_numerical_predecessor_candidate=passed,
        upper_ready_or_submitted=False,failed_parent_accepted=False,independent_completeness_witness=False)


def seq14_diagnostic(arrays,*,original,tree=None):
    np=original.np;lv,le=arrays['lower14'];pv,pe=arrays['failed14'];mask=(pv>.9125)&(pv<.91875);dv,de=pv[mask],pe[mask]
    original.require(len(lv)==len(dv)==81,'settled adverse comparison scalar coordinate changed')
    difference=le-de;absolute=np.abs(difference);indices=np.argsort(-absolute,kind='stable')[:8]
    def gaps(values,i):return [None if i==0 else float(values[i]-values[i-1]),None if i+1==len(values) else float(values[i+1]-values[i])]
    rows=[dict(mode_index_zero_based=int(i),accepted_eigenvalue=float(lv[i]),diagnostic_eigenvalue=float(dv[i]),
        accepted_modal_energy=float(le[i]),diagnostic_modal_energy=float(de[i]),signed_modal_difference=float(difference[i]),
        absolute_modal_difference=float(absolute[i]),accepted_neighbor_gaps=gaps(lv,i),diagnostic_neighbor_gaps=gaps(dv,i)) for i in indices]
    return dict(kind='NEW_MODE_LOCATION_DIAGNOSTIC_ONLY',comparison_passed=None,new_per_mode_comparisons=0,
        settled_adverse_task='t23151',settled_adverse_result=SETTLED['seq14_adverse'],
        exceeding_mode_count=int(np.count_nonzero(absolute>original.MODAL_ATOL)),largest_difference_rows=rows,
        diagnostic_only=True,block_energy_or_tolerance_change=False,accepted_lower_status_changed=False,
        upper_released=False,original_modal_disagreement_hold_remains=True,other_mode_bodies_returned=False)


ACTIONS={'seq16_tree':seq16_tree,'seq18_outer':seq18_outer,'seq20_midpoint':seq20_midpoint,'seq14_modal_diagnostic':seq14_diagnostic}


def write_new(path,value):
    body=(json.dumps(value,sort_keys=True,allow_nan=False)+'\n').encode()
    if len(body)>16384:raise RuntimeError('new scalar report exceeds16KiB')
    with path.open('xb') as stream:stream.write(body)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--case',choices=tuple(CASES),required=True);parser.add_argument('--write',action='store_true');args=parser.parse_args(argv)
    if not args.write:print(json.dumps(dict(state='FOUR_FOLLOWUP_SCALARS_NOT_EXECUTED',case=args.case)));return 0
    node,task=socket.gethostname().split('.',1)[0],os.environ.get('SCHEDULEURM_TASK_ID','')
    if (node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or re.fullmatch(r't\d+',task) is None or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN')
            or Path.cwd().resolve()!=Path(ROOT).resolve() or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+'.py')).resolve() or any(os.environ.get(k)!='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'))):raise RuntimeError('fixed new Scheduleurm scalar node/source/runtime required')
    available=next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'));affinity=len(os.sched_getaffinity(0))
    if available<1048576 or affinity<1:raise RuntimeError('one CPU/1GiB live scalar resources required')
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,MEMORY_BYTES))
    original=load_source('recorded_scalar_contract',ORIGINAL);tree=load_source('recorded_scalar_helpers',TREE)
    if (sys.version.split()[0],original.np.__version__)!=('3.10.14','2.1.3'):raise RuntimeError('original scalar runtime differs')
    binding=json.loads(tree.read_small(dict(path=str(BINDING),max_bytes=65536)));validate_binding(binding,original)
    target=Path(output(args.case));target.mkdir();identity=dict(schema=NAME,case=args.case,scheduler_task_id=task,node=node,uid=1004,gid=1008,
        runtime=dict(python=sys.version.split()[0],numpy=original.np.__version__),original_scalar_files=binding['files'][args.case],
        original_sources=binding['helpers'],start_resources=dict(cpu=1,affinity_cpu_count=affinity,mem_available_kib=available,virtual_limit_bytes=MEMORY_BYTES))
    write_new(target/'intent.json',dict(identity,state='CONSUMED_BEFORE_ONE_NEW_FOLLOWUP_ACTION'))
    arrays,_summaries=read_case(args.case,binding,original=original,tree=tree);result=ACTIONS[args.case](arrays,original=original,tree=tree)
    report=dict(identity,state='FOUR_FOLLOWUP_SCALAR_ACTION_FINISHED',result=result,scalar_fields_read=['eigenvalues','modal_energy'],
        arrays_returned_to_local=False,residual_validator_or_eigensolver_run=False,accepted_child_revalidation=False,
        settled_matches_recomputed=False,new_hashes=False,scientific_acceptance=False,full_stage1_or_energy_promoted=False,
        exit_zero_means_action_executed_not_scientific_acceptance=True)
    write_new(target/'complete.json',report);print(json.dumps(report,sort_keys=True,allow_nan=False),flush=True);return 0

if __name__=='__main__':raise SystemExit(main())
