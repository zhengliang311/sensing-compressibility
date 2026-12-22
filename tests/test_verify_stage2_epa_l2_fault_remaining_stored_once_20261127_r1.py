"""New remaining-batch stored contracts; generated artifacts only, no science."""
from contextlib import redirect_stdout
import copy
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock,patch
import uuid
import numpy as np

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests'))
from scripts.revision import verify_stage2_epa_l2_fault_remaining_stored_once_20261127_r1 as v
from scripts.revision import stage2_epa_l2_fault_remaining_20261127_r1 as w
from test_stage2_epa_l2_fault_blocks_20261127_r1 import fixture as math_fixture


def write(path,value):
    with path.open('x',encoding='utf-8') as stream:json.dump(value,stream,allow_nan=False)


SCOPES=('k0016_p000','k0006_p001','k0272_p024')


def fixture():
    math,binding,plan,plan_complete,reports,normal=math_fixture()
    root=ROOT/'logs'/('epa_l2_remaining_stored_contract_'+uuid.uuid4().hex);root.mkdir()
    plan_dir=root/'plan';plan_dir.mkdir();normal_dir=root/'normal';normal_dir.mkdir()
    plan_complete['original_lambda_by_budget']=plan['original_lambda_by_budget']
    for batch in SCOPES:
        output=root/batch;output.mkdir();part=plan['batches'][batch];part['output']=str(output)
        for key in part['owner_keys']:plan['owners'][key]['source_directory']=str(output)
    write(plan_dir/'owner_plan.json',plan);write(plan_dir/'complete.json',plan_complete)
    counts=[]
    for n in (2561885,328882):
        col=np.full(365,n//365,dtype=np.int64);col[:n%365]+=1;counts.append(col)
    normal_arrays=dict(model_sse=np.ones((365,88)),valid_count=np.column_stack([np.zeros(365,dtype=np.int64)]*44+counts*22),
        day_start_us=math['daily'].DAY_START_US)
    normal['artifacts']={k+'.npy':dict(shape=list(a.shape),dtype=str(a.dtype)) for k,a in normal_arrays.items()}
    write(normal_dir/'complete.json',normal)
    for name,a in normal_arrays.items():np.save(normal_dir/(name+'.npy'),a,allow_pickle=False)
    normalcols={(r[2],r[1],r[3]):r[5] for r in normal['ledger_rows']};specs=[]
    for index,batch in enumerate(SCOPES):
        budget=w.BATCHES[batch];owner_count=w.COUNTS[batch]
        directory=root/batch;keys=plan['batches'][batch]['owner_keys'];owners=[plan['owners'][key] for key in keys]
        assert len(owners)==owner_count
        ledger=[r for r in plan['ledger'] if r['owner_key'] in set(keys)]
        manifest=dict(schema=w.NAME,batch=batch,owner_plan_task='t39085',owners=owners,nominal_ledger=ledger,
            random_weight_denominator=99,leverage_separate=True,future_read=False)
        write(directory/'batch_manifest.json',manifest)
        model=np.tile(np.arange(1,2*owner_count+1,dtype=np.float64),(365,1));reference=model.copy()
        for j in range(owner_count):reference[:,2*j:2*j+2]*=3 if j%2==0 else .5
        arrays=dict(model_sse=model,matched_reference_sse=reference,valid_count=np.column_stack(counts*owner_count),
            fault_minus_normal_sse=model-1,day_start_us=math['daily'].DAY_START_US)
        columns=[];records=[];lam=math['planner'].LAMBDAS[budget]
        for j,owner in enumerate(owners):
            totals={};diags=dict(maximum_solve_backward_error=1e-15,**{'lambda':lam}) if owner['method']=='tikhonov' else dict(
                maximum_normalized_backward_error=1e-16,maximum_conservative_forward_error_bound=1e-15)
            for side,view in enumerate(w.VIEWS):
                column=2*j+side;n=int(arrays['valid_count'][:,column].sum());sse=float(model[:,column].sum());ref=float(reference[:,column].sum())
                totals[view]=dict(valid_count=n,model_sse=sse,matched_reference_sse=ref,rmse_original=float(np.sqrt(sse/n)),
                    matched_gain_MSE=(ref-sse)/n,prediction_coverage=1.)
                columns.append(dict(column=column,owner_key=owner['owner_key'],case=w.CASE,original_budget=budget,
                    method=owner['method'],view=view,normal_daily_column=normalcols[(budget,owner['method'],view)]))
            records.append(dict(owner_key=owner['owner_key'],original_budget=budget,method=owner['method'],
                failed_count=len(owner['failed_rows']),daily_columns=[2*j,2*j+1],totals=totals,diagnostics=diags))
        write(directory/'columns.json',columns);write(directory/'owner_records.json',records)
        complete=dict(w.specification(batch)['expected_complete'],scheduler_task_id='t99927%d'%index,node='node002',uid=1004,gid=1008,
            selected_lambda=lam,nominal_references_to_batch=len(ledger),aliased_nominal_references=sum(r['coordinate_key']!=r['owner_key'] for r in ledger),
            by_method=w.compact_statistics(records),artifacts={k+'.npy':dict(shape=list(a.shape),dtype=str(a.dtype)) for k,a in arrays.items()})
        write(directory/'complete.json',complete)
        for name,a in arrays.items():np.save(directory/(name+'.npy'),a,allow_pickle=False)
        specs.append(dict(batch=batch,node='node002',output=str(directory),expected=complete,plan=str(plan_dir),normal=str(normal_dir)))
    return specs


class RemainingL2StoredContracts(unittest.TestCase):
    def test_actual32_10_16_owner_storage_shapes_counts_weights_and_adverse_values(self):
        for spec in fixture():
            opened=[];original_load=np.load
            def load(path,*args,**kwargs):opened.append(str(path));return original_load(path,*args,**kwargs)
            with patch.object(np,'load',side_effect=load):report=v.verify_stored(spec)
            self.assertEqual(report['state'],'PASS_ORIGINAL_L2_BATCH_STORED_STATISTICS_ONLY')
            n=w.COUNTS[spec['batch']]
            self.assertEqual((report['checked_direct_owners'],report['checked_daily_columns']),(n,2*n))
            self.assertEqual(report['checked_nominal_references'],n+report['checked_alias_references'])
            self.assertEqual(report['original_random_weight_denominator'],99)
            self.assertEqual(report['original_total_valid_counts'],dict(all_network=2561885,fixed_sentinel=328882))
            self.assertTrue(report['stored_daily_counts_exact']);self.assertFalse(report['pilot_or_peer_results_read'])
            self.assertFalse(report['raw_truth_or_predictions_read']);self.assertFalse(report['prediction_or_training_recomputed'])
            self.assertEqual(len(opened),8)
            self.assertTrue(all(Path(p).parent in (Path(spec['output']),Path(spec['normal'])) for p in opened))
            self.assertLessEqual(len(json.dumps(report).encode()),32768)
            self.assertLessEqual(len(v.command_for(spec).encode()),65536)
            self.assertTrue(any(row['views']['fixed_sentinel']['negative_matched_gain'] for row in spec['expected']['by_method']))

    def test_actual_short_count_and_daily_count_lambda_alias_mismatches_hold(self):
        specs=fixture();spec=specs[0];directory=Path(spec['output']);original_read=Path.read_text
        wrong=copy.deepcopy(specs[1]);wrong['expected']['computed_owner_coordinates']=32
        with self.assertRaisesRegex(ValueError,'summary differs'):v.verify_stored(wrong)
        def corrupt(name,edit):
            def read(path,*args,**kwargs):
                body=original_read(path,*args,**kwargs)
                if path==directory/name:
                    value=json.loads(body);edit(value);return json.dumps(value)
                return body
            return read
        with patch.object(Path,'read_text',new=corrupt('columns.json',lambda x:x[0].update(case='L1__full_training'))):
            with self.assertRaisesRegex(ValueError,'L2 daily column ownership'):v.verify_stored(spec)
        def badlambda(rows):next(r for r in rows if r['method']=='tikhonov')['diagnostics']['lambda']=1e-4
        with patch.object(Path,'read_text',new=corrupt('owner_records.json',badlambda)):
            with self.assertRaisesRegex(ValueError,'nominal-budget lambda'):v.verify_stored(spec)
        def badweight(manifest):manifest['nominal_ledger'][0]['weight_denominator']=1
        with patch.object(Path,'read_text',new=corrupt('batch_manifest.json',badweight)):
            with self.assertRaisesRegex(ValueError,'manifest'):v.verify_stored(spec)
        original_load=np.load
        def badcount(path,*args,**kwargs):
            a=original_load(path,*args,**kwargs)
            if Path(path)==directory/'valid_count.npy':a=a.copy();a[0,0]-=1
            return a
        with patch.object(np,'load',side_effect=badcount):
            with self.assertRaisesRegex(ValueError,'daily truth counts'):v.verify_stored(spec)

    def test_only_original_node_after_first_copy_and_one_request(self):
        batch='k0006_p001';plan=dict(batch_rows=[list(r) for r in w.ALL_BATCH_ROWS])
        item=v.original.descriptor(batch,'node005',plan);task='t999280'
        complete=dict(v.original.expected_complete(batch,task,'node005',plan),selected_lambda=1.)
        path=(v.original.DESTINATIONS/batch/'complete.json').relative_to(v.LOCAL).as_posix()
        records={str(Path(f'{v.original.BASE}.{batch}.receipt.json').relative_to(v.LOCAL)):dict(item,state=v.original.SUBMITTED,
            task_id=task,result_sync=False,scientific_acceptance=False),
            str(Path(f'{v.original.BASE}.{batch}.first_copy.json').relative_to(v.LOCAL)):dict(task_id=task,node='node005',batch=batch,
                original=path,original_exit_code=0,original_exit_token_matches=True,first_copy_bytes_compared=True),path:complete}
        def read(key):return records[str(key)]
        with patch.object(v.original,'require_plan',return_value=plan):spec=v.bindings(batch,read)
        self.assertEqual(spec['node'],'node005');self.assertEqual(spec['output'],item['output'])
        missing=dict(records);missing.pop(str(Path(f'{v.original.BASE}.{batch}.first_copy.json').relative_to(v.LOCAL)))
        with patch.object(v.original,'require_plan',return_value=plan):
            with self.assertRaises(KeyError):v.bindings(batch,lambda key:missing[str(key)])
        directory=ROOT/'logs'/('epa_l2_remaining_stored_request_contract_'+uuid.uuid4().hex);directory.mkdir()
        report=dict(state='PASS_ORIGINAL_L2_BATCH_STORED_STATISTICS_ONLY',batch=batch,task_id=task,node='node005',uid=1004,gid=1008,
            checked_direct_owners=10,checked_daily_columns=20)
        session=Mock(selected_gateway='GPU2');session.__enter__=Mock(return_value=session);session.__exit__=Mock(return_value=False)
        session.node.return_value=v.access.transport.Result(json.dumps(report),'',0)
        factory=Mock(return_value=session)
        with patch.object(v,'BASE',directory/'result'),patch.object(v.original,'read',return_value=dict(independent='PASS',reviewed_consumer=v.SCRIPT)), \
            patch.object(v,'bindings',return_value=spec),patch.object(v.access,'KeyObservationSession',factory),redirect_stdout(io.StringIO()):
            self.assertEqual(v.main(['--batch',batch,'--execute']),0)
            self.assertEqual(v.main(['--batch',batch,'--execute']),2)
        self.assertEqual(session.node.call_count,1);self.assertEqual(factory.call_count,1)
        self.assertEqual(session.node.call_args.args[0],'node005');self.assertEqual(session.node.call_args.kwargs['timeout'],45)
        factory.reset_mock()
        with patch.object(v.original,'read',return_value=dict(independent='PASS',reviewed_consumer=v.SCRIPT)), \
            patch.object(v,'bindings',side_effect=FileNotFoundError('original first copy absent')),patch.object(v.access,'KeyObservationSession',factory),redirect_stdout(io.StringIO()):
            self.assertEqual(v.main(['--batch','k0272_p024','--execute']),2)
        factory.assert_not_called()
        for retired in ('k0006_p000','k0031_p000','k0272_p000'):
            with self.assertRaises(ValueError):v.bindings(retired,read)


if __name__=='__main__':unittest.main()
