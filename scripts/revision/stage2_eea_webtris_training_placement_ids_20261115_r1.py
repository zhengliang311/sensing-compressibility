"""Training-only geographic placements for the two accepted fixed cohorts."""
from __future__ import annotations
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = 'stage2_eea_webtris_training_placement_ids_20261115_r1'
STATE = 'TRAINING_GEOGRAPHIC_PLACEMENT_IDS_CREATED_ONLY'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
SNAPSHOT, OUTPUT = ROOT/'code_snapshots'/NAME, ROOT/'data'/NAME
PYTHON = PurePosixPath('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
EPA_SOURCE = ROOT/'code_snapshots/stage2_epa_training_placement_ids_20261114_r1/stage2_epa_training_placement_ids_20261114_r1.py'
RANK_SOURCE = ROOT/'code_snapshots/stage1b_full_training_complete_ranking_20261020_r1/stage2_stage1_guided_complete_ranking.py'
PARTITION = ROOT/'data/stage2_three_mature_random_sentinel_ids_20261111_r1/three_cases'
NODES = tuple('node%03d'%i for i in range(1,7))
CASES = {
    'eea_l0': dict(N=146,K=103,candidates=131,sentinels=15,index=101,dtype='<U7',graph_task='t7273',
        graph='stage1b_eea_air_graph_20261017_r1__full_training',
        graph_schema='stage1b_eea_air_training_graph_20261017_r1',ranking_task='t11468',
        budgets=[3,7,15,22,29,44,52,73,77,102,103,129],above_capacity_requests=4),
    'webtris_l0': dict(N=743,K=123,candidates=668,sentinels=75,index=102,dtype='<U5',graph_task='t8397',
        graph='stage1b_webtris_traffic_graph_20261018_r1__full_training',
        graph_schema='stage1b_webtris_traffic_training_graph_20261018_r1',ranking_task='t11469',
        budgets=[15,37,62,74,92,111,123,149,154,185,223,246,369,372,492,520],above_capacity_requests=0)}


def definition():
    return dict(schema=NAME,cases=CASES,root=ROOT.as_posix(),snapshot=SNAPSHOT.as_posix(),output=OUTPUT.as_posix(),
        partition=(PARTITION/'complete.json').as_posix(),partition_task='t30932',
        pure_sources=dict(epa=EPA_SOURCE.as_posix(),ranking=RANK_SOURCE.as_posix()),
        random=dict(replicates=99,replicate_ids=list(range(99)),algorithm='PCG64',
            entropy=[20261114,'case_index','replicate_id'],initial_order='ascending_original_row'),
        primary='reuse_original_t30932_constrained_candidate_order_without_recomputing',
        degree='full_cohort_unweighted_W_dist_degree_descending_then_original_row_ascending',
        coverage='candidate_great_circle_medoid_then_farthest_first_exact_ties_original_row_ascending',
        physical_qr='original_normalized_geographic_operator_at_fixed_K_complete_block_then_original_constrained_seed_and_fixed_seed_D_optimal_tail',
        physical_boundary_or_rank_unresolved='HOLD_THIS_ARM_ONLY_WITHOUT_CHANGING_K_OR_SENTINELS',
        numerical=dict(symmetry=1e-11,psd=1e-9,gram=1e-8,residual=1e-7,eigenspace=1e-8,seed_singular_value=1e-12),
        execution=dict(cpu_cores=1,ram_mib=4096,virtual_limit_bytes=4*1024**3,timeout_seconds=600,
            blas_threads=1,allowed_nodes=list(NODES),max_auto_retry=0,result_sync=False),
        validation_or_future_read=False,score_or_fit_read=False,primary_recomputed=False)


def source_inputs(case):
    s=CASES[case]; graph=ROOT/'data'/s['graph']; own=PARTITION/case
    result=dict(partition=dict(path=(PARTITION/'complete.json').as_posix(),max_bytes=32768),
        graph_complete=dict(path=(graph/'complete.json').as_posix(),max_bytes=65536),
        epa_source=dict(path=EPA_SOURCE.as_posix(),max_bytes=65536),
        rank_source=dict(path=RANK_SOURCE.as_posix(),max_bytes=65536))
    for role,parent,name,shape,dtype in (
        ('node_ids',graph,'node_ids.npy',[s['N']],s['dtype']),
        ('coordinates',graph,'coordinates_lat_lon.npy',[s['N'],2],'float64'),
        ('ranking',own,'constrained_ranking_rows.npy',[s['N']],'int64'),
        ('candidate_rows',own,'candidate_row_positions.npy',[s['candidates']],'int64'),
        ('candidate_ids',own,'candidate_physical_ids.npy',[s['candidates']],s['dtype']),
        ('sentinel_rows',own,'fixed_sentinel_row_positions.npy',[s['sentinels']],'int64'),
        ('sentinel_ids',own,'fixed_sentinel_physical_ids.npy',[s['sentinels']],s['dtype'])):
        result[role]=dict(path=(parent/name).as_posix(),filename=name,shape=shape,dtype=dtype,max_bytes=65536)
    result['adjacency']=dict(path=(graph/'W_dist.npz').as_posix(),max_bytes=8*1024**2)
    return result


def read_json(path,bound):
    with Path(path).open('rb') as stream: body=stream.read(bound+1)
    if not 0<len(body)<=bound: raise ValueError('bound metadata differs')
    return json.loads(body)


def _module(name,path):
    spec=importlib.util.spec_from_file_location(name,Path(path)); result=importlib.util.module_from_spec(spec)
    sys.modules[name]=result;spec.loader.exec_module(result)
    return result


def modules():
    return _module('accepted_epa_geographic_placement',EPA_SOURCE),_module('accepted_complete_ranking',RANK_SOURCE)


def load_math():
    epa,core=modules()
    if epa.RANK_CORE!=RANK_SOURCE or core.INDEPENDENCE_TOL!=1e-12:
        raise RuntimeError('accepted pure source interface differs')
    return dict(epa=str(Path(epa.__file__).resolve()),ranking=str(Path(core.__file__).resolve()))


def bind(case,partition,graph,a,weights,np):
    s=CASES[case];n=s['N'];c=s['candidates']
    if (partition.get('schema'),partition.get('scheduler_task_id'),partition.get('state'))!=(
        'stage2_three_mature_random_sentinel_ids_20261111_r1','t30932','ADOPTED_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY'):
        raise ValueError('original fixed partition differs')
    selected=[x for x in partition['results'] if x.get('case')==case]
    if len(selected)!=1: raise ValueError('exact original partition case required')
    p=selected[0]
    if (p['N'],p['K_op'],p['candidate_capacity'],p['fixed_sentinel_count'],p['ranking_task'],
        p['original_budgets'],p['original_above_capacity_requests'],p['baseline_extra_mandatory_physical_ids'])!=(
        n,s['K'],c,s['sentinels'],s['ranking_task'],s['budgets'],s['above_capacity_requests'],[]):
        raise ValueError('original partition policy or budget differs')
    if (graph.get('schema'),graph.get('scheduler_task_id'),graph.get('state'),graph.get('view'))!=(
        s['graph_schema'],s['graph_task'],'TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY','full_training'):
        raise ValueError('original geographic graph differs')
    sources=source_inputs(case)
    for role,array in a.items():
        declaration=sources[role];name=declaration['filename']
        original=graph['artifacts'][name] if role in ('node_ids','coordinates') else p['artifacts'][name]
        if (array.shape!=tuple(declaration['shape']) or array.dtype!=np.dtype(declaration['dtype'])
            or original['shape']!=declaration['shape'] or original['dtype']!=declaration['dtype']):
            raise ValueError('original declared physical axis differs: '+role)
    ids,ranks=a['node_ids'],a['ranking'];candidates,sentinels=a['candidate_rows'],a['sentinel_rows']
    if (len(np.unique(ids))!=n or not np.array_equal(np.sort(ranks),np.arange(n))
        or not np.array_equal(candidates,ranks[:c]) or not np.array_equal(np.sort(ranks[c:]),sentinels)
        or sentinels.tolist()!=p['fixed_sentinel_row_positions']
        or a['sentinel_ids'].tolist()!=p['fixed_sentinel_physical_ids']
        or not np.array_equal(ids[candidates],a['candidate_ids']) or not np.array_equal(ids[sentinels],a['sentinel_ids'])):
        raise ValueError('fixed physical partition or primary order differs')
    coordinates=a['coordinates'];decl=graph['artifacts']['W_dist.npz']
    if (not np.isfinite(coordinates).all() or np.any(np.abs(coordinates[:,0])>90) or np.any(np.abs(coordinates[:,1])>180)
        or weights.shape!=(n,n) or weights.dtype!=np.float64 or not np.isfinite(weights).all()
        or decl['shape']!=[n,n] or decl['dtype']!='float64' or int(np.count_nonzero(weights))!=decl['nnz']):
        raise ValueError('declared geographic coordinates or weights differ')
    scale=max(1.,float(np.max(np.abs(weights))))
    if np.max(np.abs(weights-weights.T))>1e-11*scale or np.min(weights)<-1e-11*scale:
        raise ValueError('physical graph is not symmetric nonnegative')
    return candidates,sentinels


def complete_physical_order(weights,candidates,k,epa,core,np):
    seed,status,values,basis=epa.physical_order(weights,candidates,k,core,np)
    if seed is None:return None,status,values,basis
    low=basis[:,:k]
    try:
        cholesky=np.linalg.cholesky(low[seed].T@low[seed])
        whitened=np.linalg.solve(cholesky,low.T)
        leverage=np.einsum('kn,kn->n',whitened,whitened)
        if not np.isfinite(leverage).all() or np.any(leverage < -core.TIE_ATOL):
            raise core.RankingContractError('D-optimal marginal gains are not finite and non-negative')
        gain=np.log1p(np.maximum(leverage,0.))
        remaining=np.setdiff1d(candidates,seed)
        tail=core._stable_descending_nodes(remaining,gain)
        order=np.concatenate((seed,tail)).astype(np.int64,copy=False)
    except (np.linalg.LinAlgError,core.RankingContractError) as error:
        return None,dict(status,state='HOLD_CANDIDATE_BASIS_RANK',reason=str(error)),values,basis
    return order,dict(status,candidate_complete_order_length=len(order),oversampling='original_fixed_seed_D_optimal'),values,basis


def make_orders(case,candidates,coordinates,weights,epa,core,np):
    s=CASES[case];ascending=np.sort(candidates)
    degrees=np.count_nonzero(weights>0.,axis=1)-(np.diag(weights)>0.)
    orders={'multilayer_informed_primary':candidates.tolist(),
        'physical_degree':ascending[np.lexsort((ascending,-degrees[ascending]))].tolist(),
        'spatial_coverage':epa.coverage_order(coordinates,candidates,np).tolist()}
    for replicate in range(99):
        rng=np.random.Generator(np.random.PCG64(np.random.SeedSequence([20261114,s['index'],replicate])))
        orders['uniform_random_%02d'%replicate]=rng.permutation(ascending).tolist()
    physical,status,values,basis=complete_physical_order(weights,candidates,s['K'],epa,core,np)
    if physical is not None:orders['physical_only_QR']=physical.tolist()
    for order in orders.values():
        if not np.array_equal(np.sort(order),ascending):raise ValueError('one arm changed the fixed candidate population')
    return orders,status,values,basis


def run(case,output,task,node,np,sp,epa,core):
    inputs=source_inputs(case)
    partition=read_json(inputs['partition']['path'],32768);graph=read_json(inputs['graph_complete']['path'],65536)
    arrays={role:np.load(x['path'],allow_pickle=False) for role,x in inputs.items() if 'filename' in x}
    weights=sp.load_npz(inputs['adjacency']['path']).toarray()
    candidates,sentinels=bind(case,partition,graph,arrays,weights,np)
    orders,physical,values,basis=make_orders(case,candidates,arrays['coordinates'],weights,epa,core,np)
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    record=dict(schema=NAME,case=case,physical_node_ids=arrays['node_ids'].tolist(),candidate_rows=candidates.tolist(),
        fixed_sentinel_rows=sentinels.tolist(),budgets=CASES[case]['budgets'],orders=orders,physical_only_QR=physical,
        primary_order_recomputed=False,validation_or_future_read=False)
    with (output/'placement_orders.json').open('x',encoding='utf-8') as stream:json.dump(record,stream,sort_keys=True,allow_nan=False)
    for name,array in [('physical_eigenvalues.npy',values),('physical_basis.npy',basis)]:
        with (output/name).open('xb') as stream:np.save(stream,array,allow_pickle=False)
    s=CASES[case]
    report=dict(schema=NAME,state=STATE,case=case,scheduler_task_id=task,node=node,uid=1004,gid=1008,
        N=s['N'],K=s['K'],candidate_count=len(candidates),sentinel_count=len(sentinels),budgets=s['budgets'],
        original_above_capacity_requests=s['above_capacity_requests'],partition_task='t30932',graph_task=s['graph_task'],
        order_count=len(orders),random_replicates=99,physical_only_QR=physical,
        five_arm_family_complete='physical_only_QR' in orders,primary_order_reused=True,
        outputs=['placement_orders.json','physical_eigenvalues.npy','physical_basis.npy'],
        maximum_original_budget_equals_candidate_capacity=max(s['budgets'])==len(candidates),
        validation_or_future_read=False,score_or_fit_read=False,service_acceptance=False,scientific_acceptance=False)
    body=json.dumps(report,sort_keys=True,allow_nan=False).encode('utf-8')
    if len(body)>32768:raise RuntimeError('original compact summary bound exceeded')
    with (output/'complete.json').open('xb') as stream:stream.write(body)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--case',choices=CASES,required=True)
    parser.add_argument('--write',action='store_true');args=parser.parse_args(argv)
    if not args.write:print(json.dumps(dict(state='PREPARED_NOT_EXECUTED',case=args.case)));return 0
    if read_json(SNAPSHOT/(NAME+'.json'),65536)!=definition():raise RuntimeError('frozen two-case definition differs')
    node=socket.gethostname().split('.',1)[0];task=os.environ.get('SCHEDULEURM_TASK_ID','')
    if (node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or not re.fullmatch(r't\d+',task)
        or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN') or Path.cwd().resolve()!=Path(ROOT).resolve()
        or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+'.py')).resolve() or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
        or sys.version.split()[0]!='3.10.14'
        or any(os.environ.get(k)!='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'))):
        raise RuntimeError('original Scheduleurm compute/runtime/BLAS1 context required')
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,4*1024**3))
    import numpy as np
    import scipy
    import scipy.sparse as sp
    if (np.__version__,scipy.__version__)!=('2.1.3','1.13.1'):raise RuntimeError('original numerical runtime differs')
    load_math();epa,core=modules()
    print(json.dumps(run(args.case,OUTPUT/args.case,task,node,np,sp,epa,core),sort_keys=True));return 0


if __name__=='__main__':raise SystemExit(main())
