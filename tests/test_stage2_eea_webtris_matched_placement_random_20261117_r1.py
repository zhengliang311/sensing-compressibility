"""New random-block contract only; synthetic two-case original publication shapes."""
import contextlib
import copy
import importlib.util
import io
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from scripts.revision import stage2_eea_webtris_matched_placement_random_20261117_r1 as w
from scripts.revision import stage2_epa_matched_placement_scoring_20261115_r1 as helper
from scripts.revision import stage2_train_only_sample_lmmse_validation as kernel
from scripts.revision import stage2_epa_guideline_scoring_20261109_r1 as scoring

REPO=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('accepted_loss_synthetic_fixtures',
    REPO/'tests/test_eea_webtris_matched_placement_scoring_20261117_r1.py')
fixtures=importlib.util.module_from_spec(spec);spec.loader.exec_module(fixtures)
memory_output=fixtures.memory_output


@contextlib.contextmanager
def random_fixture(case):
    with fixtures.synthetic(case) as f:
        for name in w.base.DETERMINISTIC:f.orders['orders'][name]=[0,1,2]
        for index in (1,2,11,22,98):f.orders['orders']['uniform_random_%02d'%index]=[2,1,0]
        f.orders['orders']['uniform_random_03']=[1,2,0]
        ledger=w.base.build_ledger(case,f.orders['orders']);columns=[];totals=[];owners={};cursor=0
        for row in ledger:
            if row['status']=='exact_set_alias':row['daily_columns']=owners[row['owner_key']];continue
            row['daily_columns']=dict(zip(w.VIEWS,(cursor,cursor+1)));owners[row['owner_key']]=row['daily_columns']
            for view in w.VIEWS:
                identity=dict(coordinate_key=row['coordinate_key'],view=view);original=f.primary['results'][f.s['budgets'].index(row['budget'])]['views'][view]
                columns.append(identity);totals.append(dict(identity,model_sse=original['sum_squared_error'],
                    matched_reference_sse=original['matched_reference_sum_squared_error'],valid_count=original['target_observation_count']))
            cursor+=2
        complete=dict(schema=w.base.NAME,state=w.base.STATE,case=case,shard='deterministic',
            scheduler_task_id=w.PILOTS[case][0],node=w.PILOTS[case][1],uid=1004,gid=1008,
            output=w.output_for(case,'deterministic').as_posix(),order_names=list(w.base.DETERMINISTIC),
            budgets=f.s['budgets'],views=list(w.VIEWS),calendar_days=f.s['days'],native_rows=f.s['rows'],
            primary_prediction_recomputed=False,future_read=False,random_scoring_performed=False,
            ledger_rows=len(ledger),daily_columns=cursor)
        f.predecessor={'complete.json':complete,'ledger.json':ledger,'columns.json':columns,'point_totals.json':totals}
        f.reader=lambda path,limit:copy.deepcopy(f.predecessor[Path(path).name])
        f.owner_loader=lambda case,shard,expected:w.load_owner_metadata(case,shard,expected,reader=f.reader)
        yield f


def run_synthetic(case,f,output='memory/random',helper_module=helper,truth_loader=None):
    return w.run(case,shard='random00_10',task='t999',node='node003',output=output,loaded=f.loaded,
        placement_complete=f.complete,placement_orders=f.orders,kernel=kernel,scoring=scoring,
        helper=helper_module,truth_loader=truth_loader or (lambda:f.truth),owner_loader=f.owner_loader)


class NewRandomBlockContracts(unittest.TestCase):
    def test_definition_and_no_primary_array_or_future_dependencies(self):
        self.assertEqual(json.loads((REPO/'configs'/(w.NAME+'.json')).read_text(encoding='utf-8')),w.definition())
        self.assertEqual(w.SHARDS,('random00_10',))
        self.assertEqual(list(w.ALL_SHARDS.values()),[(i,i+11) for i in range(0,99,11)])
        for case in w.CASES:
            sources=w.source_inputs(case)
            self.assertFalse(any(k.startswith('primary_prediction') or k.startswith('primary_score') for k in sources))
            self.assertEqual(set(k for k in sources if k.startswith('deterministic_')),
                {'deterministic_complete','deterministic_ledger','deterministic_columns','deterministic_point_totals'})
            self.assertFalse(any('future' in x['path'] for x in sources.values()))
            self.assertEqual(w.specification(case)['random_stop'],11)

    def test_bound_base_source_loading_at_installed_snapshot(self):
        fake=SimpleNamespace();seen=[]
        loader=SimpleNamespace(exec_module=lambda module:seen.append(module))
        specification=SimpleNamespace(name='accepted_eea_webtris_daily_scoring',loader=loader)
        with patch.object(w,'__file__',(w.SNAPSHOT/(w.NAME+'.py')).as_posix()),\
                patch.object(w.importlib.util,'spec_from_file_location',return_value=specification) as create,\
                patch.object(w.importlib.util,'module_from_spec',return_value=fake),\
                patch.object(w.importlib,'import_module',side_effect=AssertionError('unbound import')):
            self.assertIs(w._base_module(),fake)
        self.assertEqual(create.call_args.args[1],w.BASE_WORKER);self.assertEqual(seen,[fake])

    def test_full_original_family_direct_owners_across_blocks(self):
        with random_fixture('eea_l0') as f:
            ledger=w.build_global_ledger('eea_l0',f.orders['orders']);by={r['coordinate_key']:r for r in ledger}
            self.assertEqual(len(ledger),103*2)
            self.assertEqual(sum(len(w.group_ledger(ledger,g)) for g in w.ALL_SHARDS),99*2)
            for row in ledger:
                owner=by[row['owner_key']]
                self.assertEqual(owner['owner_key'],owner['coordinate_key'])
                self.assertNotEqual(owner['status'],'exact_set_alias')
                self.assertEqual((row['case'],row['budget'],sorted(row['selected_rows'])),
                    (owner['case'],owner['budget'],sorted(owner['selected_rows'])))
                self.assertLessEqual(ledger.index(owner),ledger.index(row))
            later=by['eea_l0/uniform_random_11/k1']
            self.assertEqual(later['owner_key'],'eea_l0/uniform_random_01/k1')
            self.assertEqual(later['owner_shard'],'random00_10')
            with self.assertRaisesRegex(ValueError,'later acceptance'):
                w.load_owner_metadata('eea_l0','random00_10',ledger,reader=f.reader)

    def test_two_case_native_kernel_first_prediction_truth_order_and_pooled_losses(self):
        for case in w.CASES:
            with self.subTest(case=case),random_fixture(case) as f,memory_output() as store:
                calls=[];trace=[]
                def predict(*args):calls.append(tuple(args[1]));trace.append('prediction');return helper.predict_selected(*args)
                def truth():self.assertEqual(trace,['prediction']);trace.append('truth');return f.truth
                with contextlib.redirect_stdout(io.StringIO()):
                    report=run_synthetic(case,f,helper_module=SimpleNamespace(predict_selected=predict),truth_loader=truth)
                self.assertEqual(report['status_counts'],dict(computed=3,exact_set_alias=19))
                self.assertEqual(len(calls),3);self.assertEqual(trace.count('truth'),1)
                self.assertNotIn((0,),calls);self.assertNotIn((0,1),calls)
                self.assertEqual(report['random_range'],[0,11]);self.assertEqual(report['ledger_rows'],22)
                self.assertFalse(report['primary_prediction_recomputed']);self.assertFalse(report['future_read'])
                self.assertFalse(report['inference_or_count_selection'])
                ledger=json.loads(store['memory/random/ledger.json']);totals=json.loads(store['memory/random/point_totals.json'])
                arrays={name:np.load(io.BytesIO(store['memory/random/'+name+'.npy']),allow_pickle=False)
                    for name in ('model_sse','matched_reference_sse','valid_count')}
                self.assertEqual(arrays['model_sse'].shape,(2,6))
                expected=w.common_day_counts(case,f.loaded)
                for c,point in enumerate(totals):
                    self.assertTrue(np.array_equal(arrays['valid_count'][:,c],expected[:,c%2]))
                    for name,array in arrays.items():
                        self.assertTrue(np.isclose(array[:,c].sum(),point[name],
                            rtol=0. if name=='valid_count' else 1e-12,atol=0. if name=='valid_count' else 1e-8))
                by={row['coordinate_key']:row for row in ledger}
                within=by[case+'/uniform_random_02/k1']
                self.assertEqual(within['daily_columns'],by[case+'/uniform_random_01/k1']['daily_columns'])
                self.assertEqual(within['daily_source'],w.output_for(case,'random00_10').as_posix())
                self.assertEqual(by[case+'/uniform_random_00/k1']['owner_shard'],'deterministic')
                self.assertEqual(list(store)[-1],'memory/random/complete.json')
                self.assertFalse(any('prediction' in path for path in store))

    def test_changed_external_counts_hold_without_complete(self):
        with random_fixture('eea_l0') as f,memory_output() as store:
            f.predecessor['point_totals.json'][0]['valid_count']+=1
            with self.assertRaisesRegex(ValueError,'alias valid count'),contextlib.redirect_stdout(io.StringIO()):
                run_synthetic('eea_l0',f)
            self.assertNotIn('memory/random/complete.json',store)

    def test_changed_predecessor_owner_or_column_identity_rejected(self):
        for mutation in ('owner','column'):
            with self.subTest(mutation=mutation),random_fixture('webtris_l0') as f:
                if mutation=='owner':f.predecessor['ledger.json'][2]['owner_key']='webtris_l0/physical_degree/k1'
                else:f.predecessor['columns.json'][1]['view']='all_network'
                with self.assertRaisesRegex(ValueError,'owner'):
                    f.owner_loader('webtris_l0','deterministic',w.build_global_ledger('webtris_l0',f.orders['orders']))

    def test_remaining_blocks_not_executable_in_first_release(self):
        with random_fixture('eea_l0') as f:
            with self.assertRaisesRegex(ValueError,'only original first'):
                w.run('eea_l0',shard='random11_21',task='t999',node='node003',output='not-created',loaded=f.loaded,
                    placement_complete=f.complete,placement_orders=f.orders,kernel=kernel,scoring=scoring,helper=helper,
                    truth_loader=lambda:f.truth,owner_loader=f.owner_loader)


if __name__=='__main__':unittest.main()
