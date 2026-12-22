"""Independent checks for sensing-compressibility 8e98d18736b9cab97f20013e77aa7770f2906de3.

Run python Sensing_R1_checks.py /path/to/repository using Python 3.11+, NumPy 2.1+,
SciPy and pandas. No network or panel data required. Reads the pinned result tables
and prior archive, then tests small constructed examples against repository code.
No final-test or development observations are loaded. Assertions must be enabled.
"""
import argparse
import csv
import hashlib
import itertools
import json
import math
import sys
import zipfile
from collections import defaultdict
from pathlib import Path
import numpy as np
import pandas as pd

P2, MI = 'graph_bayes_a_optimal', 'mi_greedy'
G, LW = 'multilayer_graph_prior', 'cov_only_prior'
M25, EPA, PEMS = 'webtris_m25_L0', 'epa_us_multiyear_N689', 'pems_d4_fwy101_L0'
VIEWS = ('sentinel', 'full_network', 'unretained')
FILES = {
    'q1_q2_representation':4, 'q3_prior_forecast':2520, 'q4_placement_comparison':840,
    'q4_decoder_comparison':348, 'q5_fault_resilience':2376
}
def numbers(obj):
    if isinstance(obj, (int,float)) and not isinstance(obj,bool):
        yield obj
    elif isinstance(obj,dict):
        yield from numbers(list(obj.values()))
    elif isinstance(obj,list):
        for child in obj:
            yield from numbers(child)

def verify(root):
    r = root/'workflow/03_diagnosis/batch_001_vertical_pilot_probes/results'
    data = (r/'pilot_results.json').read_bytes().replace(b'\r\n',b'\n')
    assert hashlib.sha256(data).hexdigest() == 'b5585d133eb6a03b2732eee7f2602ca03710e8321d339d733323a1e939c12a0e'
    obj = json.loads(data)
    arc = r/'before_cycle_1.zip'
    assert hashlib.sha256(arc.read_bytes()).hexdigest() == '2a9a657b325192390a401ade4d6971cda9278537db802bcf601f10f1334eecde'
    with zipfile.ZipFile(arc) as z:
        previous = json.loads(z.read('pilot_results.json'))
    ns = list(numbers(obj))
    assert all(map(math.isfinite,ns))
    fields = 0
    for name,count in FILES.items():
        assert len(obj[name]) == count
        with (r/(name+'.csv')).open(newline='',encoding='utf-8') as fh:
            for row,truth in zip(csv.DictReader(fh),obj[name],strict=True):
                assert row.keys() == truth.keys()
                for k,x in truth.items():
                    assert row[k] == ('' if x is None else str(x)), (name,k,row[k],x)
                    fields += 1
    print('Rows, CSV fields, finite JSON numbers:',sum(FILES.values()),fields,len(ns))
    assert fields==116136 and len(ns)==82657
    panels = obj['panels']
    c = pd.DataFrame(obj['q3_prior_forecast'])
    p = pd.DataFrame(obj['q4_placement_comparison'])
    f = pd.DataFrame(obj['q5_fault_resilience'])
    d = pd.DataFrame(obj['q4_decoder_comparison'])
    key = ['scale_id','placement','view','b']
    actual = p.set_index(key).rmse
    assert actual.index.is_unique
    group = ['scale_id','placement','view','predictor']
    curves = {tuple(row[k] for k in group):row for row in obj['curve_errors']}
    seen = set()
    for g,x in c.groupby(group):
        k = g[0]
        seen.add(g)
        x = x.sort_values('b')
        assert x.b.tolist()==panels[k]['budgets']
        y = actual.reindex(pd.MultiIndex.from_frame(x[key])).to_numpy()
        np.testing.assert_allclose(x.actual_rmse,y)
        e = x.predicted_rmse.to_numpy()-y
        np.testing.assert_allclose(x.error,e,atol=1e-12)
        metrics = dict(rmse=np.mean(e**2)**.5,mae=abs(e).mean(),
                       worst_underestimate=max(0,-e.min()),
                       integrated_abs_nrmse=np.trapezoid(abs(e)/panels[k]['training_rms_scale'],
                                                         x.b/panels[k]['n']))
        for m,val in metrics.items():
            np.testing.assert_allclose([*x[m],curves[g][m]],val,rtol=1e-11,atol=1e-12)
    assert seen==set(curves) and len(seen)==len(obj['curve_errors'])==288
    groups = defaultdict(list)
    for row in obj['q5_fault_resilience']:
        groups[tuple(row[i] for i in ('b','scenario','outage','view'))].append(row)
    for rows in groups.values():
        assert len({row['placement'] for row in rows})==len(rows)==6
        for x in rows:
            pos = np.array([[y['normal_rmse'],y['rmse']] for y in rows])
            diff = pos - [x['normal_rmse'],x['rmse']]
            dominant = (diff<=0).all(axis=1)&(diff<0).any(axis=1)
            assert x['pareto']==(not dominant.any())
            assert abs(x['degradation']-(x['rmse']-x['normal_rmse']))<1e-11
    assert len(groups)==396
    print('Verified 288 curves and 396 Pareto groups.')
    return obj,previous,c,p,f,d

def area(t):
    b = t.index.to_numpy()
    return pd.Series(np.trapezoid(t.to_numpy(),b,axis=0)/(b[-1]-b[0]),index=t.columns)

def contrasts(obj,previous,c,p,f,d):
    panels = obj['panels']
    q = c[(c.placement==P2)&(c.view=='sentinel')]
    print('\nQ3: actual, graph and LW endpoint declines in percent. Final column is inner graph/LW sentinel RMSE.')
    for k,m in panels.items():
        x=q[q.scale_id==k].pivot(index='b',columns='predictor',values='predicted_rmse')
        x['actual']=q[(q.scale_id==k)&(q.predictor==LW)].set_index('b').actual_rmse
        print(k, (100*(1-x.iloc[-1]/x.iloc[0]))[['actual',G,LW]].round(3).to_list(),
              round(m['kappa_lw']/m['kappa_lw_self'],6))
        for a,kap in [(G,'kappa_graph'),(LW,'kappa_lw'),('naive_scale_baseline',None)]:
            y=x['actual'].to_numpy()
            v=x[a].to_numpy()
            rmse=lambda w: float(np.mean((w-y)**2)**.5)
            print(' ',a,'raw / fitted / worst low / relative / scalar oracle',
                  np.round([rmse(v/m[kap]) if kap else rmse(v),rmse(v),max(0,max(y-v)),
                            rmse(v)/y.mean(),rmse(v*((y@v)/(v@v)))],5))
        if k in (M25,PEMS):
            eps = 50 if k==M25 else 27
            print('  Illustrative only. First crossing at',eps,
                  {a:next(iter(x.index[x[a]<=eps]),None) for a in ('actual',G,LW)})
    t = c.drop_duplicates(['scale_id','placement','view','predictor']).pivot(
        index=['scale_id','view','placement'],columns='predictor',values='rmse')
    print('Graph curve wins vs LW by view\n',(t[G]<t[LW]).groupby(level=[0,1]).sum())
    print('P2 graph and LW curve RMSE\n',t.xs(P2,level=2)[[G,LW]].round(5))
    for k in panels:
        svc=p[(p.scale_id==k)&(p.view=='sentinel')].pivot(index='b',columns='placement',values='rmse')
        for a in (G,LW):
            x=c[(c.scale_id==k)&(c.view=='sentinel')&(c.predictor==a)].pivot(
                index='b',columns='placement',values='predicted_rmse')
            regret=np.mean([svc.loc[b,pl]/svc.loc[b].min()-1 for b,pl in x.idxmin(axis=1).items()])
            print(k,a,'P2 predicted wins vs MI',sum(x[P2]<x[MI]),'mean relative placement regret',regret)
    for view in VIEWS:
        a=p[p.view==view].pivot(index=['scale_id','b'],columns='placement',values='rmse')
        print('\nP2 wins vs others at',view, a.gt(a[P2],axis=0).sum().to_dict())
        for k,x in a.groupby(level=0):
            x=x.droplevel(0)
            w = x[P2]<x[MI]
            print(k,'P2 beats MI at',x.index[w].tolist(),'P2/MI means, then width-weighted',
                  np.round([x[[P2,MI]].mean(),area(x)[[P2,MI]]],5).tolist())
        if view=='sentinel':
            print('Best of eight counts',a.idxmin(axis=1).value_counts().to_dict())
    for k in panels:
        x=p[(p.scale_id==k)&(p.placement!='random_mean')].copy()
        x['sse']=x.mse*x.mean_cells
        s=x.pivot(index=['placement','b'],columns='view',values='sse')
        print('Retained SSE fraction, maximum absolute across deterministic designs',k,
              abs(1-s.unretained/s.full_network).max())
        if k==EPA:
            row=s.loc[(P2,483)]
            print('EPA P2 483 retained SSE / fraction',row.full_network-row.unretained,
                  1-row.unretained/row.full_network)
    for k in (EPA,PEMS):
        for data in (previous,obj):
            m=data['panels'][k]
            print(k,m['weights'],sorted(m['covariance_cv'],key=lambda v:v['mse'])[:2],
                  'LW',m['covariance_cv'][0]['mse'])
        assert previous['panels'][k]['sentinel']==panels[k]['sentinel']
        def table(data):
            z=pd.DataFrame(data['q4_placement_comparison'])
            return z[(z.view=='sentinel')&(z.scale_id==k)].pivot(index='b',columns='placement',values='rmse')
        old,new=table(previous),table(obj)
        print('Old, new, difference',pd.DataFrame([old.mean(),new.mean(),(new-old).mean()])[[P2,'random_mean']])
        print('P2 new minus old', (new-old)[P2].round(6).tolist())
    dec=d[d.view=='sentinel'].pivot(index=['scale_id','b'],columns='decoder',values='rmse')
    print('D3 wins',int((dec['D3_causal_st_graph_ridge']<dec['D1_graph_reg_lmmse']).sum()),len(dec))
    for scenario,x in f[(f.outage==.3)&(f.view=='sentinel')].groupby('scenario'):
        t=x.pivot(index='b',columns='placement',values='rmse')[[P2,'P4_p05','P4_p10']]
        print('\n',scenario,'P4(.05) wins',sum(t.P4_p05<t[P2]))
        print(pd.DataFrame(dict(mean11=t.mean(),mean8=t.drop([372,492,520]).mean(),
                                mean6=t.loc[[37,74,147,221,368,515]].mean(),area=area(t))).round(6))
    print('Leverage stress, P2 sentinel, mean over 11 budgets')
    print(f[(f.view=='sentinel')&(f.scenario=='high_leverage')&(f.placement==P2)].groupby('outage').rmse.mean())

def toy_checks(root):
    sys.dont_write_bytecode=True
    sys.path.insert(0,str(root.resolve()))
    from sensingcompress.v2 import prior_forecast as pf, representation as rep
    from sensingcompress.v2.decoders import Decoder
    print('\nConstructed examples only')
    print('Proposition 1',rep.proposition_one())
    rng=np.random.default_rng(147)
    n=7
    a,c=[rng.normal(size=(n,10)) for _ in range(2)]
    A,C=a@a.T+np.eye(n),c@c.T+np.eye(n)
    shift=rng.normal(size=n)
    M=C+np.outer(shift,shift)
    D=np.arange(1,n+1,dtype=float)
    q=D**2*np.array([0,0,0,1,1,0,1])
    def gain(A,H):
        return np.linalg.solve(H@A@H.T,H@A).T
    def loss(B,H,M):
        E=np.eye(n)-B@H
        return q@np.diag(E@M@E.T)
    def masked(H,M):
        B=gain(A,H)
        L=gain(M,H)
        penalty=np.sum(q[:,None]*(((B-L)@H@M@H.T)*(B-L)))
        np.testing.assert_allclose(loss(B,H,M),loss(L,H,M)+penalty,atol=1e-10)
        assert penalty>=-1e-10
    s=np.arange(3)
    J=np.eye(n)[s]
    masks=np.array(list(itertools.product([0,1],repeat=3)))
    for m in masks:
        masked(J[m.astype(bool)],M)
    u0=np.array([.64,.75,.90])
    iid=np.where(masks,u0,1-u0).prod(1)
    corr=.5*iid
    corr[0]+=.25
    corr[-1]+=.25
    for label,prob in [('independent',iid),('correlated',corr)]:
        u=prob@masks
        scaled=masks/u
        K=(J@C@J.T)*(scaled.T@(prob[:,None]*scaled))
        B0=np.linalg.solve(K,J@C).T
        fixed=q@np.diag(C-B0@J@C)
        direct=aware=0.
        for m,p in zip(masks,prob,strict=True):
            H=J[m.astype(bool)]
            direct+=p*loss(B0,(m/u)[:,None]*J,C)
            aware+=p*loss(gain(C,H),H,C)
        np.testing.assert_allclose(fixed,direct)
        assert aware<=fixed+1e-10
        if label=='independent':
            v=pf.posterior_variances(C,D,np.r_[u,np.ones(n-3)],s,[len(s)])[0]
            np.testing.assert_allclose(q@(v/D**2),fixed)
        print(label,'mask-aware vs fixed total weighted loss',round(aware,6),round(fixed,6))
    # Two independent components. One has no retained observation.
    lap=np.kron(np.eye(2),np.array([[1.,-1.],[-1.,1.]]))
    model=Decoder('D2',np.zeros((5,4)),np.zeros(4),np.ones(4),np.eye(4),lap,False,1e-6)
    try:
        model.predict([0],np.array([[1.]]),np.array([[True]]))
    except np.linalg.LinAlgError as exc:
        print('D2 unanchored-component failure reproduced:',exc)
    else:
        print('Solve returned despite mathematical singularity. Rank',
              np.linalg.matrix_rank(1e-6*lap+np.diag([1.,0,0,0])))
    # An exact standardized gain transforms back to the measured value, then clipping changes it.
    model=Decoder('D1',np.zeros((5,4)),np.zeros(4),np.ones(4),np.eye(4),lap,True)
    assert model.predict([0],np.array([[-3.]]),np.array([[True]]))[0,0]==0.
    print('Negative measured input clipped at retained site, as expected.')

if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Run without -O to enable checks')
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('repository',type=Path,nargs='?',default=Path('.'))
    root=ap.parse_args().repository
    contrasts(*verify(root))
    toy_checks(root)
