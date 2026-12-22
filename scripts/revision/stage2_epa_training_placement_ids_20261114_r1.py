"""Freeze EPA training-only placement orders; never load observations or scores."""
from __future__ import annotations
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = 'stage2_epa_training_placement_ids_20261114_r1'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
SNAPSHOT, OUTPUT = ROOT/'code_snapshots'/NAME, ROOT/'data'/NAME
PYTHON = PurePosixPath('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
RANK_CORE = ROOT/'code_snapshots/stage1b_full_training_complete_ranking_20261020_r1/stage2_stage1_guided_complete_ranking.py'
IDS = ROOT/'data/stage2_epa_88101_baseline_sentinel_ids_20261107_r1/two_cases/complete.json'
CASES = {
 'L1__full_training': dict(N=76,K=63,sentinels=13,index=1,graph_task='t26934',boundary_task='t26116',
   graph='stage1b_epa_88101_l1_full_training_graph_20261101_r1',suffix='',
   budgets=[2,4,8,11,15,23,32,38,47,53,63]),
 'L2__full_training': dict(N=312,K=272,sentinels=40,index=2,graph_task='t26960',boundary_task='t26120',
   graph='stage1b_epa_88101_seven_training_graphs_20261102_r1',suffix='L2__full_training',
   budgets=[6,16,31,47,62,94,136,156,204,218,272])}
NODES = tuple('node%03d'%i for i in range(1,7))


def definition():
    return dict(schema=NAME,cases=CASES,ids=IDS.as_posix(),rank_core=RANK_CORE.as_posix(),
        root=ROOT.as_posix(),snapshot=SNAPSHOT.as_posix(),output=OUTPUT.as_posix(),
        random=dict(replicates=99,replicate_ids=list(range(99)),algorithm='PCG64',
                    entropy=[20261111,'case_index','replicate_id'],initial_order='ascending_original_row'),
        degree='full_cohort_unweighted_W_dist_degree_descending_then_original_row_ascending',
        coverage='candidate_great_circle_medoid_then_farthest_first_exact_ties_original_row_ascending',
        physical_qr='original_normalized_geographic_operator_at_fixed_K_complete_block_then_original_constrained_rank_revealing_seed',
        primary='reuse_t30664_original_candidate_order_unchanged',
        physical_boundary_unresolved='HOLD_THIS_ARM_ONLY_WITHOUT_CHANGING_K_OR_SENTINELS',
        numerical=dict(symmetry=1e-11,psd=1e-9,gram=1e-8,residual=1e-7,eigenspace=1e-8),
        execution=dict(cpu_cores=1,ram_mib=4096,virtual_limit_bytes=4*1024**3,
                       timeout_seconds=600,blas_threads=1,allowed_nodes=list(NODES),max_auto_retry=0,result_sync=False),
        validation_or_future_read=False,score_or_fit_read=False,primary_recomputed=False)


def source_inputs(case):
    item=CASES[case]; graph=ROOT/'data'/item['graph']/item['suffix']
    return dict(ids=dict(path=IDS.as_posix(),max_bytes=32768),
        graph_complete=dict(path=(graph/'complete.json').as_posix(),max_bytes=65536),
        node_ids=dict(path=(graph/'node_ids.npy').as_posix(),max_bytes=65536),
        coordinates=dict(path=(graph/'coordinates_lat_lon.npy').as_posix(),max_bytes=65536),
        adjacency=dict(path=(graph/'W_dist.npz').as_posix(),max_bytes=8*1024**2),
        rank_core=dict(path=RANK_CORE.as_posix(),max_bytes=65536))


def small_json(path,bound):
    with Path(path).open('rb') as stream: body=stream.read(bound+1)
    if not 0<len(body)<=bound: raise ValueError('bound JSON differs')
    return json.loads(body)


def bind(case,ids,graph,node_ids,coordinates,weights,np):
    item=CASES[case]; n,k=item['N'],item['K']
    if (ids.get('schema'),ids.get('scheduler_task_id'),ids.get('state')) != (
        'stage2_epa_88101_baseline_sentinel_ids_20261107_r1','t30664',
        'ADOPTED_BASELINE_AND_FIXED_SENTINEL_TRAINING_IDS_BOUND_ONLY'):
        raise ValueError('accepted fixed-ID origin differs')
    matches=[row for row in ids['results'] if row.get('case')==case]
    if len(matches)!=1: raise ValueError('one original cohort required')
    row=matches[0]
    if (graph.get('schema'),graph.get('scheduler_task_id'),graph.get('case'),graph.get('boundary_task_id'),graph.get('state')) != (
        item['graph'],item['graph_task'],case,item['boundary_task'],'TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY'):
        raise ValueError('accepted full-training geographic graph origin differs')
    artifacts=graph['artifacts']
    for name,shape,dtype in [('node_ids.npy',[n],'<U11'),('coordinates_lat_lon.npy',[n,2],'float64'),('W_dist.npz',[n,n],'float64')]:
        if (artifacts[name].get('shape'),artifacts[name].get('dtype')) != (shape,dtype):
            raise ValueError('original geographic artifact axes differ')
    ranking=np.asarray(row['ranking_row_positions'],dtype=np.int64)
    candidates=np.asarray(row['candidate_row_positions'],dtype=np.int64)
    sentinel=np.asarray(row['fixed_sentinel_row_positions'],dtype=np.int64)
    if (node_ids.shape!=(n,) or node_ids.dtype!=np.dtype('U11') or len(np.unique(node_ids))!=n
        or ranking.shape!=(n,) or not np.array_equal(np.sort(ranking),np.arange(n))
        or not np.array_equal(candidates,ranking[:k]) or not np.array_equal(sentinel,ranking[k:])
        or len(sentinel)!=item['sentinels'] or row['baseline_extra_mandatory_physical_ids']!=[]
        or row['original_training_N']!=n or row['original_K']!=k or row['baseline_candidate_capacity']!=k
        or node_ids[ranking].tolist()!=row['ranked_physical_ids']
        or node_ids[candidates].tolist()!=row['candidate_physical_ids']
        or node_ids[sentinel].tolist()!=row['fixed_sentinel_physical_ids']):
        raise ValueError('fixed physical partition or original order differs')
    if (coordinates.shape!=(n,2) or coordinates.dtype!=np.float64 or not np.isfinite(coordinates).all()
        or np.any(np.abs(coordinates[:,0])>90) or np.any(np.abs(coordinates[:,1])>180)
        or weights.shape!=(n,n) or weights.dtype!=np.float64 or not np.isfinite(weights).all()
        or int(np.count_nonzero(weights))!=artifacts['W_dist.npz']['nnz']):
        raise ValueError('geographic arrays differ from their own original declaration')
    scale=max(1.,float(np.max(np.abs(weights))))
    if np.max(np.abs(weights-weights.T))>1e-11*scale or np.min(weights)<-1e-11*scale:
        raise ValueError('physical graph is not symmetric nonnegative')
    return candidates,sentinel


def coverage_order(coordinates,candidates,np):
    rows=np.sort(candidates); radians=np.radians(coordinates[rows])
    lat,lon=radians[:,0],radians[:,1]
    h=np.sin((lat[:,None]-lat[None,:])/2)**2+np.cos(lat[:,None])*np.cos(lat[None,:])*np.sin((lon[:,None]-lon[None,:])/2)**2
    distances=2*np.arcsin(np.sqrt(np.clip(h,0.,1.)))
    selected=[int(np.argmin(distances.sum(axis=1)))]; remaining=np.ones(len(rows),dtype=bool); remaining[selected]=False
    nearest=distances[:,selected[0]].copy()
    while remaining.any():
        available=np.flatnonzero(remaining); pick=int(available[np.argmax(nearest[available])])
        selected.append(pick); remaining[pick]=False; nearest=np.minimum(nearest,distances[:,pick])
    return rows[np.asarray(selected)]


def physical_order(weights,candidates,k,rank_core,np):
    weights=weights.copy(); weights[weights<0.]=0.; np.fill_diagonal(weights,0.); weights=(weights+weights.T)*.5
    degree=weights.sum(axis=1); positive=degree>0.; inverse=np.zeros(len(weights)); inverse[positive]=1/np.sqrt(degree[positive])
    operator=np.diag(positive.astype(float))-inverse[:,None]*weights*inverse[None,:]
    values,vectors=np.linalg.eigh(operator); scale=max(1.,float(np.max(np.abs(operator))))
    if values[0]<-1e-9*scale: raise ValueError('new physical operator PSD failed')
    values[np.abs(values)<=1e-9*scale]=0.
    gram=vectors.T@vectors
    if not np.allclose(gram,np.eye(len(weights)),rtol=1e-8,atol=1e-8): raise ValueError('new physical basis Gram failed')
    residual=operator@vectors-vectors*values[None,:]
    maximum=float(np.max(np.linalg.norm(residual,axis=0)/np.maximum(1.,np.abs(values))))
    if not np.isfinite(maximum) or maximum>1e-7: raise ValueError('new physical basis residual failed')
    perturb=float(np.linalg.norm(residual))+max(1.,float(np.max(np.abs(values))))*float(np.linalg.norm(gram-np.eye(len(weights)),ord=2))
    ends=[i for i in range(1,len(weights)) if values[i]-values[i-1]>1e-8*max(1.,abs(float(values[i-1])),abs(float(values[i])))+2*perturb]+[len(weights)]
    diagnostic=dict(fixed_K=k,complete_block_ends=ends,maximum_residual=maximum,isolated_nodes=int((~positive).sum()))
    if k not in ends: return None,dict(diagnostic,state='HOLD_K_CUTS_COMPLETE_EIGENSPACE'),values,vectors
    try:
        order=rank_core._rank_revealing_seed(vectors[:,:k],k_op=k,deployable=np.sort(candidates),mandatory=np.empty(0,dtype=np.int64))
        singular_values=np.linalg.svd(vectors[order,:k],compute_uv=False)
        diagnostic['candidate_seed_minimum_singular_value']=float(singular_values[-1]) if len(singular_values) else None
        if len(singular_values)!=k or singular_values[-1]<=rank_core.INDEPENDENCE_TOL:
            raise rank_core.RankingContractError('K_op coverage prefix is not numerically full rank')
    except rank_core.RankingContractError as error:
        return None,dict(diagnostic,state='HOLD_CANDIDATE_BASIS_RANK',reason=str(error)),values,vectors
    return order,dict(diagnostic,state='FIXED_K_PHYSICAL_ORDER_CREATED'),values,vectors


def make_orders(case,candidates,coordinates,weights,rank_core,np):
    item=CASES[case]; ascending=np.sort(candidates)
    degrees=np.count_nonzero(weights>0.,axis=1)-(np.diag(weights)>0.)
    orders={'multilayer_informed_primary':candidates.tolist(),
        'physical_degree':ascending[np.lexsort((ascending,-degrees[ascending]))].tolist(),
        'spatial_coverage':coverage_order(coordinates,candidates,np).tolist()}
    for replicate in range(99):
        rng=np.random.Generator(np.random.PCG64(np.random.SeedSequence([20261111,item['index'],replicate])))
        orders['uniform_random_%02d'%replicate]=rng.permutation(ascending).tolist()
    physical,status,values,basis=physical_order(weights,candidates,item['K'],rank_core,np)
    if physical is not None: orders['physical_only_QR']=physical.tolist()
    for order in orders.values():
        if not np.array_equal(np.sort(order),ascending): raise ValueError('one arm changed fixed candidate population')
    return orders,status,values,basis


def run(case,output,task,node,np,sp,rank_core):
    inputs=source_inputs(case); meta=lambda role:small_json(inputs[role]['path'],inputs[role]['max_bytes'])
    ids,graph=meta('ids'),meta('graph_complete')
    node_ids=np.load(inputs['node_ids']['path'],allow_pickle=False)
    coordinates=np.load(inputs['coordinates']['path'],allow_pickle=False)
    weights=sp.load_npz(inputs['adjacency']['path']).toarray()
    candidates,sentinels=bind(case,ids,graph,node_ids,coordinates,weights,np)
    orders,physical,values,basis=make_orders(case,candidates,coordinates,weights,rank_core,np)
    output=Path(output); output.mkdir(parents=True,exist_ok=False)
    record=dict(schema=NAME,case=case,physical_node_ids=node_ids.tolist(),fixed_sentinel_rows=sentinels.tolist(),
        candidate_rows=candidates.tolist(),budgets=CASES[case]['budgets'],orders=orders,
        physical_only_QR=physical,primary_order_recomputed=False,validation_or_future_read=False)
    with (output/'placement_orders.json').open('x',encoding='utf-8') as stream: json.dump(record,stream,sort_keys=True,allow_nan=False)
    for name,value in [('physical_eigenvalues.npy',values),('physical_basis.npy',basis)]:
        with (output/name).open('xb') as stream: np.save(stream,value,allow_pickle=False)
    report=dict(schema=NAME,state='TRAINING_PLACEMENT_IDS_CREATED_ONLY',case=case,scheduler_task_id=task,node=node,uid=1004,gid=1008,
        N=CASES[case]['N'],candidate_count=len(candidates),sentinel_count=len(sentinels),budgets=CASES[case]['budgets'],
        order_count=len(orders),random_replicates=99,physical_only_QR=physical,
        five_arm_family_complete=physical['state']=='FIXED_K_PHYSICAL_ORDER_CREATED',
        outputs=['placement_orders.json','physical_eigenvalues.npy','physical_basis.npy'],
        primary_order_reused=True,maximum_budget_all_orders_same_set=True,
        maximum_budget_prediction_policy='REUSE_ACCEPTED_PRIMARY_SET_NOT_ORDERING_ONLY_RECOMPUTATION',
        validation_or_future_read=False,score_or_fit_read=False,service_acceptance=False,scientific_acceptance=False)
    with (output/'complete.json').open('x',encoding='utf-8') as stream: json.dump(report,stream,sort_keys=True,allow_nan=False)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('--case',choices=CASES,required=True); parser.add_argument('--write',action='store_true'); args=parser.parse_args(argv)
    if not args.write: print(json.dumps(dict(state='PREPARED_NOT_EXECUTED',case=args.case))); return 0
    if small_json(SNAPSHOT/(NAME+'.json'),65536)!=definition(): raise RuntimeError('frozen placement definition differs')
    node=socket.gethostname().split('.',1)[0]; task=os.environ.get('SCHEDULEURM_TASK_ID','')
    if (node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or not re.fullmatch(r't\d+',task)
        or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN') or Path.cwd().resolve()!=Path(ROOT).resolve()
        or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+'.py')).resolve() or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
        or sys.version.split()[0]!='3.10.14'): raise RuntimeError('original Scheduleurm compute/runtime context required')
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,4*1024**3))
    import numpy as np
    import scipy
    import scipy.sparse as sp
    if (np.__version__,scipy.__version__)!=('2.1.3','1.13.1'): raise RuntimeError('original numerical runtime differs')
    spec=importlib.util.spec_from_file_location('accepted_ranking_core',Path(RANK_CORE)); core=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=core; spec.loader.exec_module(core)
    print(json.dumps(run(args.case,OUTPUT/args.case,task,node,np,sp,core),sort_keys=True)); return 0


if __name__=='__main__': raise SystemExit(main())
