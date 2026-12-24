"""Offline Round 7 evidence replay and synthetic challenge cases, Python 3.11+.
Usage: python Round7_TierW_Probes.py /path/to/repo [extracted_results_dir]
Use code at 8a5620a6 or archive 043b407d with its v2 dependencies.
No real arrays, network calls or scheduler access. All mock records are invented.
Optional final argument --fallback-check reruns one synthetic test with a temporary
in-memory diagnostic wrapper around scipy.linalg.eigh for matrices up to 64 rows.
The challenge cases document current behavior. Rerun to assess subsequent fixes.
"""
import collections as co
from hashlib import sha256
from pathlib import Path
from statistics import mean
import json, math, pickle, sys, tempfile
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import numpy as np

ROOT = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(ROOT))
ARCHIVE = ROOT / 'workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/results'
R = Path(sys.argv[2]).resolve() if len(sys.argv)>2 else ARCHIVE
MASK = 'mask_averaged_mismatched_risk'
REPLAY = 'oof_historical_d1_replay'
A, B = 'option_a_partial_pool', 'option_b_regime_envelope'

def parse(path):
    def unique(pairs):
        assert len(dict(pairs)) == len(pairs), 'duplicate JSON key'
        return dict(pairs)
    return json.loads(path.read_bytes(), object_pairs_hook=unique)

def numbers(v):
    if isinstance(v, (dict,list)):
        for u in (v.values() if isinstance(v,dict) else v):
            yield from numbers(u)
    elif type(v) in (int,float):
        assert math.isfinite(v)
        yield v

def archive():
    files = parse(R/'provenance/remote_receipt_sha256.json')['files']
    jobs = parse(R/'provenance/scheduleurm_tasks_r7.json')
    names = {p.relative_to(R).as_posix() for p in R.rglob('*.json')}
    assert names == set(files) | {'provenance/remote_receipt_sha256.json','provenance/scheduleurm_tasks_r7.json'}
    if ARCHIVE.exists():
        print('Archive equality after CRLF normalization:',sum(
              (R/p).read_bytes().replace(b'\r\n',b'\n')==(ARCHIVE/p).read_bytes().replace(b'\r\n',b'\n') for p in names))
    size = count = 0
    for name,r in files.items():
        p = R/name
        assert sha256(p.read_bytes()).hexdigest() == r['remote_sha256'] == r['local_sha256']
        assert p.stat().st_size == r['bytes']
        count += sum(1 for _ in numbers(parse(p)))
        size += r['bytes']
    print('Receipts, bytes, finite non-boolean numbers:',len(files),size,count)
    print('Job states:',co.Counter(j.get('status') for j in jobs.values()))
    job=jobs['t47599']
    print('t47599 seconds:',job['finished_at']-job['started_at'])
    panels = {}
    n_npz = n_inv = calendars = complete = 0
    def h(arr):
        return sha256(pickle.dumps(arr,protocol=5)).hexdigest()
    for file in R.rglob('*manifest.json'):
        m = parse(file)
        for k,d in m['panels'].items():
            if 'n_sites' not in d:
                print('Unmaterialized:',k,d.get('status'))
                continue
            assert k not in panels
            panels[k]=d
            for key in ['train','meta','val']:
                assert len(bytes.fromhex(m['sha256'][k+'/'+key+'.npz']))==32
                n_npz+=1
            inv=d['future_row_invariance']
            assert len(inv)==9 and all(len(bytes.fromhex(x))==32 for x in inv.values())
            n_inv+=len(inv)
            delta=np.timedelta64({'5min':5,'15min':15,'h':60}[d['sampling']],'m')
            dates=np.arange(np.datetime64(d['train_date_range'][0]),np.datetime64(d['val_date_range'][0]),delta).astype('datetime64[ns]').view(np.int64)
            calendars += h(dates)==inv['dates_train_ns']
            complete += h(np.ones((len(dates),d['n_sites']),bool,order='F'))==inv['mask_train']
    print('Panels, NPZ entries, invariance entries, matching calendar/full-mask digests:',len(panels),n_npz,n_inv,calendars,complete)
    return panels

def area(rows):
    points={}
    for r in rows:
        x,y=r['effective_b'],math.sqrt(r['sse']/r['cells'])
        assert math.isclose(y,r['rmse']) and math.isclose(points.setdefault(x,y),y)
    xs=sorted(points)
    if len(xs)==1: return points[xs[0]]
    return sum((v-u)*(points[v]+points[u])/2 for u,v in zip(xs,xs[1:]))/(xs[-1]-xs[0])

def rehearsals(panels):
    primary = ('P2_phys','P2_std','MI','random','top_var')
    counts = co.Counter()
    q = co.defaultdict(list)
    all_panels=set()
    effects=[]
    for p in sorted(R.rglob('phase2c_results.json')):
        (name,r),=parse(p).items()
        prm=r['parameters']
        assert name not in all_panels and name in panels
        all_panels.add(name)
        assert parse(p.parent/'restart/restart_check.json')['changed_scientific_fields']==0
        assert prm['sparse_graph_layers'] and prm['realized_backend']=='sparse_csr'
        net=r['matched_rewiring']
        print('Physical minus mean rewired retention',name,net['physical_only_retention']-net['rewired_1layer_mean'])
        counts['CSR replay']+=1
        counts['sparse std+optw']+=int(all(prm['spectral'][k]['used_sparse'] for k in ('K_std','K_optw')))
        if name=='simbench_L1':
            z=parse(p.with_name('phase2c_resources.json'))
            print('SimBench L1 support, seconds, peak MiB:',prm['n_supported'],sum(z[k][name][0]['seconds'] for k in ('fit','score')),max(z[k][name][0]['peak_rss_mb'] for k in ('fit','score')))
        def by_group(rows,group):
            buckets=co.defaultdict(list)
            for x in rows: buckets[x[group],x['rotation']].append(x)
            return {k:[area(buckets[k,i]) for i in range(3)] for k in dict.fromkeys(x[group] for x in rows)}
        curves=by_group(r['rotations'],'placement')
        score={k:mean(v) for k,v in curves.items()}
        for row in r['rotation_summary']:
            assert math.isclose(score[row['placement']],row['achieved_width_rmse'],rel_tol=1e-9)
        alpha=by_group(r['alpha_sweep'],'alpha')
        for a,k in [(0.,'P2_std'),(1.,'P2_phys')]: np.testing.assert_allclose(alpha[a],curves[k],rtol=1e-9)
        winner=min(primary,key=score.get)
        counts[winner]+=1
        threshold=min(score[k] for k in primary[2:])
        for k in primary[:2]: counts['fixed '+k]+=int(score[k]<threshold)
        for i in range(3):
            counts['rotation P2 pair wins']+=int(min(curves[k][i] for k in primary[:2])<min(curves[k][i] for k in primary[2:]))
        best=min((mean(v),k) for k,v in alpha.items() if 0<k<1)
        gain=100*(1-best[0]/score[winner])
        if gain>0: effects.append(gain)
        counts['interior beats endpoints']+=int(gain>0)
        better_draws=sum(score['random_repeated_'+str(i)]<score[winner] for i in range(10))
        print(name,winner,'best interior alpha',best[1],'gain %',round(gain,4),'better random draws',better_draws)
        rows=r['q3']['budget_sufficiency']
        for policy in (A,B,'pooled_legacy','latest_three_max','all_six_max'):
            qr=[v for v in rows if v['method']==policy]
            assert len(qr)==5
            for x in qr: q[policy,x['predictor']].append(x)
            if policy not in (A,B): continue
            z=next(x for x in qr if x['predictor']==MASK)
            print(' ',policy[7], 'all FF/decl',sum(x['false_feasible'] for x in qr),sum(x['declarations'] for x in qr),
                  'mask FF/decl, FA/achievable, boundary FF/decl',*(z[k] for k in
                  ('false_feasible','declarations','false_abstain','achievable','boundary_false_feasible','boundary_declarations')))
            if name=='eea_germany_L0' and policy==B:
                print(' Germany paired',z['paired_excess_vs_option_a'])
                print(' Germany deletion FF/decl',[(b.get('ff'),b.get('declarations')) for b in z['delete_one_block_sensitivity']['blocks']])
    print(counts,'range of positive interior gain (%)',min(effects),max(effects))
    print('Unscored materializations',sorted(set(panels)-all_panels))
    for (policy,predictor),rows in q.items():
        if predictor not in (MASK,REPLAY): continue
        print(policy,predictor,'queries, FF, declarations, FA, achievable, served:',*(sum(r[k] for r in rows) for k in
              ('queries','false_feasible','declarations','false_abstain','achievable')),sum(r['declarations']-r['false_feasible'] for r in rows))

def d4():
    allpairs=0
    for p in sorted(R.glob('canary/*json')):
        m=parse(p)
        for layout in m['layouts']:
            assert m['retained'][:layout['b']]==layout['retained'] and not set(layout['retained']).intersection(m['sentinels'])
        def group(records):
            d={(r['model'],r['b'],r['seed']):r for r in records}
            assert len(d)==len(records)==42
            return d
        for name,r in m['panels'].items():
            gpu,cpu=group(r['per_seed']),group(r['cpu']['per_seed'])
            assert gpu.keys()==cpu.keys()
            for k in gpu:
                assert gpu[k]['stop_epoch']==cpu[k]['stop_epoch']<80
                assert gpu[k]['n_cells']==cpu[k]['n_cells']
                allpairs+=1
            for x in [*gpu.values(),*cpu.values(),*r['baselines']]:
                assert math.isclose(math.sqrt(x['sse']/x['n_cells']),x['rmse'])
            print(name,'max absolute paired RMSE gap',max(abs(gpu[k]['rmse']-cpu[k]['rmse']) for k in gpu))
            for b in m['budgets']:
                by_model={mod:[gpu[mod,b,s]['rmse'] for s in m['seeds']] for mod in m['variants']}
                lin={x['model']:x['rmse'] for x in r['baselines'] if x['b']==b}
                assert len(set(x['n_cells'] for x in [*gpu.values(),*r['baselines']] if x['b']==b))==1
                signed=by_model.pop('D4_signed_readout')
                mass=mean(gpu['D4_signed_readout',b,s]['sentinel_negative_weight_mass_mean'] for s in m['seeds'])
                print('  sentinel mean negative mass, affine L1:',mass,1+2*mass)
                paired=[min(v[i] for v in by_model.values())-y for i,y in enumerate(signed)]
                print(' ',b,'signed, next/best D4, linear',mean(signed),min(map(mean,by_model.values())),lin,'signed wins',sum(x>0 for x in paired),'/3')
    print('Exact epoch matches',allpairs)


def ogc():
    from scripts.v2 import acquire_stage3a_hydrology as hydro
    api=hydro.nwis
    loc=dict(id='USGS-A',site_type_code='ST')
    series=dict(monitoring_location_id=loc['id'],begin='2018-01-01',end='2022-12-31',**api.DISCHARGE)
    calls=[]
    def fetch(url,context,**kwargs):
        fmt=parse_qs(urlsplit(url).query)['f'][0]
        calls.append(fmt)
        if fmt=='csv':
            return b'monitoring_location_id,time,unit_of_measure,value\nUSGS-A,2023-01-01,ft^3/s,999\n'
        data=dict(monitoring_location_id='USGS-A',time='2018-02-03',value=7,unit_of_measure='ft^3/s',**api.DISCHARGE)
        return json.dumps({'features':[{'properties':data}]}).encode()
    with tempfile.TemporaryDirectory() as tmp, patch.object(api,'_ssl_context',object), \
            patch.object(api,'_metadata',return_value=([loc],[series])),patch.object(api,'_get_bytes',fetch):
        args=SimpleNamespace(source='usgs-l2',data_root=Path(tmp),max_sites=1,workers=1,resume=False)
        log=hydro.Downloads(args)
        try:
            _,rows=hydro._usgs_ogc_acquire(args,log)
            print('OGC out-of-window CSV silently recovered:',calls,log.audit,rows)
        except ValueError as exc:
            print('OGC rejected out-of-window response:',str(exc),calls)
        print('Full-page check, same CSV, limit=1:')
        try: print(api._daily_batch_csv(['USGS-A'],'2018-01-01','2022-12-31',None,limit=1))
        except ValueError as exc: print('rejected',exc)

def protocol():
    from sensingcompress.v2 import scaling_protocol as sc
    laws=[lambda c:20,lambda c:c//5,lambda c:c/5,lambda c:c/4,lambda c:7*c//10,
          lambda c:7*c/10,lambda c:2*math.sqrt(c),lambda c:c**.75]
    sizes=(60,120,200,300,420,560,680,786)
    def row(c,f,law):
        d=sc.canonical_budget_grid(c,n_supported=round(c/f))
        return dict(d,hit_index=next((j for j,b in enumerate(d['effective_budgets']) if b>=law(c)),None))
    for cs,f in [(sizes,1.),((60,100,120,172,250,320,555,786),.9)]:
        probs=[]
        for law in laws:
            rows=[row(c,f,law) for c in cs]
            target=row(9000,f,law)
            j=target.pop('hit_index')
            probs.append(sc.DiscreteFirstHitHazardModel().fit(rows).predict_distribution([target])[0,j])
        print('Eight law minimum, fraction',f,min(probs))
    for amplitude in (0,.01):
        rows=[dict(row(c,1,laws[2]),d_eff=30.,c_sigma=.5,missing_rate=.01+amplitude*(i%2)) for i,c in enumerate(sizes)]
        target=dict(sc.canonical_budget_grid(9000),d_eff=30.,c_sigma=.5,missing_rate=.01)
        model=sc.DiscreteFirstHitHazardModel().fit(rows)
        p=model.predict_distribution([target])[0]
        print('Alternating missingness increment, elasticity, P(1800), modal category:',amplitude,
              model.beta_[0]/model.scale_[0],p[target['effective_budgets'].index(1800)],
              (target['effective_budgets']+['no hit'])[np.argmax(p)])

    # Diagnostic only. Same one-feature hazard likelihood, alternative parent-class ridge.
    class GenericRidge(sc.DiscreteFirstHitHazardModel):
        _ridge=sc._IntervalModel._ridge
    for cls in [sc.DiscreteFirstHitHazardModel,GenericRidge]:
        model=cls(('log_n',)).fit(rows)
        p=model.predict_distribution([target])[0]
        print('Size only',cls.__name__, 'elasticity, P(1800):',model.beta_[0]/model.scale_[0],p[target['effective_budgets'].index(1800)])
    train=[dict(row(c,1,laws[2]),level='L1',parent_group=f'train-{i}',is_l2_derived_thinning=False,
                metric='standardized') for i,c in enumerate(sizes)]
    t=dict(target_id='T-standardized',level='L2',parent_group='hold',is_l2_derived_thinning=False,
           n_candidates=1800,n_supported=2000,budgets=[0,1,2,5],effective_budgets=[1,2,5],zero_anchor=0,
           eps_ratio=.5,baseline_scale=1.,metric='standardized',placement='P2_phys',rotation=0)
    freeze=sc.export_frozen_predictions(train,[t])
    print('Metric in predictions?', 'metric' in freeze['predictions'][0])
    polluted=dict(t,errors=[3,3,3,3],standardized_errors=[2,2,2,2],physical_cells=11)
    print('Hidden response invariance:',freeze==sc.export_frozen_predictions(train,[polluted]))
    try: print('Duplicate target count accepted:',len(sc.export_frozen_predictions(train,[t,t])['predictions']))
    except ValueError as exc: print('Duplicate rejected',exc)
    for metric in ('standardized','physical'):
        physical=[1.,.4,.3,.2]
        standard=[1.,.8,.7,.6]
        outcome=dict(t,metric=metric,physical_errors=physical,standardized_errors=standard,
                     errors=standard if metric=='standardized' else physical)
        try:
            report=sc.score_frozen_predictions(freeze,[outcome])
            print('Hits for generic errors from',metric,report['metrics']['path_a']['n_hits'])
        except ValueError as exc: print('Rejected',metric,exc)
    a=dict(train[0],dataset='usgs',site_ids=['USGS-001'],variable='q',window_start='2022-01-01',window_end='2022-12-31')
    b=dict(t,dataset='usgs',parent_group=a['parent_group'],site_ids=['usgs::001'],variable='q',window_start=a['window_start'],window_end=a['window_end'])
    try: sc.export_frozen_predictions([a],[b])
    except ValueError as exc: print('Cross-format overlapping label rejected:',exc)
    else: raise AssertionError('same-window alias accepted')

def spectrum():
    import scipy
    from scipy import sparse
    from sensingcompress.v2 import representation as rep
    print('NumPy and SciPy versions',np.__version__,scipy.__version__)
    import threadpoolctl
    print('BLAS', [(t.get('version'),t.get('architecture')) for t in threadpoolctl.threadpool_info() if t['user_api']=='blas'])
    n=400
    adj=sparse.diags([1.]*4,[1-n,-1,1,n-1],shape=(n,n),format='csr')
    graph=sparse.kron(sparse.eye(4),adj,format='csr')
    train=np.outer([-1.,1.],np.repeat([1.,-1.,-1.,1.],n))
    val=np.outer([-1.,1.],np.ones(4*n))
    modes,_,info=rep.sparse_basis_and_bandwidth(rep.sparse_laplacian(graph),train,graph=graph)
    k=info['k_resolved']
    print('Round 6 disconnected graph K and held energy:',k,rep._projected_energy(val,modes[:,:k]).sum())
    lap=rep._laplacian(np.ones((24,24))-np.eye(24))
    print('Complete graph, subset_by_index (21,23), requested 3, received',
          len(scipy.linalg.eigh(lap,subset_by_index=(21,23),check_finite=False)[0]))
    try: print('Expanded highest block size',len(rep._fixed_spectrum(lap,2,highest=True)[0]))
    except IndexError as exc: print('Short eigenvalue return failure:',exc)

def fallback_check():
    """Demonstration only. Keep the checkout untouched."""
    import scipy.linalg as la
    import pytest
    original=la.eigh
    log=[]
    def checked(a,*args,**kw):
        vals,vecs=original(a,*args,**kw)
        if 'subset_by_index' in kw:
            i,j=kw['subset_by_index']
            if len(vals)!=j-i+1:
                assert len(a)<=64
                log.append((len(a),i,j,len(vals)))
                v,u=original(a,driver="evd")
                return v[i:j+1],u[:,i:j+1]
        return vals,vecs
    case=str(ROOT/'tests/test_v2_vertical_pilot.py')+'::test_runner_finishes_fitting_and_forecasting_before_validation'
    with patch.object(la,'eigh',checked):
        status=pytest.main(['-q',case,'-p','no:cacheprovider','--tb=short'])
    print('Synthetic in-memory fallback events (n, i, j, returned):',log)
    assert status==0

if __name__=='__main__':
    rehearsals(archive())
    d4()
    ogc()
    protocol()
    spectrum()
    if '--fallback-check' in sys.argv[3:]: fallback_check()
