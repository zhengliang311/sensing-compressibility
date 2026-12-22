"""New remaining-block dependency and cross-publication contracts, synthetic only."""
import contextlib
import copy
import importlib.util
import io
import json
from pathlib import Path
import unittest

import numpy as np

from scripts.revision import stage2_eea_webtris_matched_placement_random_remaining_20261117_r1 as w

REPO=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('random_first_fixture',
    REPO/'tests/test_stage2_eea_webtris_matched_placement_random_20261117_r1.py')
fixtures=importlib.util.module_from_spec(spec);spec.loader.exec_module(fixtures)


def publication_fact(report):
    return dict(case=report['case'],shard=report['shard'],task_id=report['scheduler_task_id'],node=report['node'],
        output=report['output'],schema=report['schema'],state=report['state'],
        daily_columns=report['daily_columns'],ledger_rows=report['ledger_rows'])


@contextlib.contextmanager
def remaining_fixture(case):
    with fixtures.random_fixture(case) as f:
        f.orders['orders']['uniform_random_12']=[0,2,1]
        f.orders['orders']['uniform_random_13']=[0,2,1]
        first_out=w.output_for(case,'random00_10').as_posix()
        with fixtures.memory_output() as first_store,contextlib.redirect_stdout(io.StringIO()):
            first_report=fixtures.run_synthetic(case,f,output=first_out)
        f.owner_documents={str(w.output_for(case,'deterministic')/name):value for name,value in f.predecessor.items()}
        f.owner_documents.update({name:json.loads(body) for name,body in first_store.items() if name.endswith('.json')})
        f.receipts=[publication_fact(f.predecessor['complete.json']),publication_fact(first_report)]
        f.reads=[]
        def reader(path,bound):
            f.reads.append(str(path));return copy.deepcopy(f.owner_documents[str(path)])
        f.owner_reader=reader
        yield f


def run_remaining(case,f,shard='random11_21'):
    return w.run(case,shard=shard,task='t1000',node='node004',output=w.output_for(case,shard).as_posix(),
        loaded=f.loaded,placement_complete=f.complete,placement_orders=f.orders,owner_receipts=f.receipts,
        kernel=fixtures.kernel,scoring=fixtures.scoring,helper=fixtures.helper,
        truth_loader=lambda:f.truth,owner_reader=f.owner_reader)


class RemainingContracts(unittest.TestCase):
    def test_fixed_config_and_conditional_dependency_inputs(self):
        self.assertEqual(json.loads((REPO/'configs'/(w.NAME+'.json')).read_text(encoding='utf-8')),w.definition())
        self.assertEqual(len(w.SHARDS),8);self.assertNotIn('random00_10',w.SHARDS)
        with remaining_fixture('eea_l0') as f:
            sources=w.source_inputs('eea_l0','random11_21',f.receipts)
            self.assertEqual(sum(k.startswith('owner_') for k in sources),8)
            self.assertFalse(any(k.startswith('deterministic_') or k.startswith('primary_prediction') for k in sources))
            self.assertFalse(any(x['path'].endswith('model_sse.npy') for x in sources.values()))
            empty=w.source_inputs('eea_l0','random11_21',[])
            self.assertFalse(any(k.startswith('owner_') for k in empty))

    def test_dependency_graph_keeps_original_weights_and_direct_cross_group_owner(self):
        with remaining_fixture('eea_l0') as f:
            plan=w.dependency_plan('eea_l0',f.orders['orders']);groups={r['shard']:r for r in plan['remaining_ranges']}
            row=groups['random11_21']
            self.assertEqual(row['ledger_rows'],22);self.assertEqual(row['new_owner_coordinates'],1)
            self.assertEqual(row['local_alias_coordinates'],1)
            self.assertEqual(set(row['external_owner_keys']),{'deterministic','random00_10'})
            self.assertEqual(sum(r['ledger_rows'] for r in groups.values()),88*2)
            ledger=w.build_global_ledger('eea_l0',f.orders['orders']);by={r['coordinate_key']:r for r in ledger}
            alias=by['eea_l0/uniform_random_13/k2'];owner=by[alias['owner_key']]
            self.assertEqual(owner['coordinate_key'],'eea_l0/uniform_random_12/k2')
            self.assertEqual(owner['owner_shard'],'random11_21')
            self.assertEqual(owner['daily_source'],w.output_for('eea_l0','random11_21').as_posix())
            # Duplicates remain in the ledger; only their numerical owner is reused.
            self.assertEqual(len([r for r in ledger if r['order_name'].startswith('uniform_random_')]),99*2)

    def test_original_order_plan_has_no_artificial_previous_group_dependency(self):
        # Supported metadata-only input with unique two-row sets in each group.
        orders={name:list(range(131)) for name in w.base.ALL_ORDERS}
        for i in range(99):orders['uniform_random_%02d'%i]=list(range(i+1,131))+list(range(i+1))
        plan=w.dependency_plan('eea_l0',orders)
        for group in plan['remaining_ranges']:
            for owner in group['external_owner_keys']:
                self.assertLess(w.OWNER_ORDER.index(owner),w.OWNER_ORDER.index(group['shard']))
        # At least one later block is independent of the immediately preceding random block.
        self.assertTrue(any(list(w.ALL_SHARDS)[list(w.ALL_SHARDS).index(g['shard'])-1]
            not in g['external_owner_keys'] for g in plan['remaining_ranges']))

    def test_two_cases_bind_first_real_schema_compute_only_new_owner_and_pool(self):
        for case in w.CASES:
            with self.subTest(case=case),remaining_fixture(case) as f,fixtures.memory_output() as store:
                with contextlib.redirect_stdout(io.StringIO()):report=run_remaining(case,f)
                self.assertEqual(report['status_counts'],dict(computed=1,exact_set_alias=21))
                self.assertEqual(report['daily_columns'],2);self.assertEqual(report['random_range'],[11,22])
                self.assertEqual(report['owner_publication_facts'],f.receipts)
                self.assertEqual(len(f.reads),8);self.assertTrue(all(p.endswith('.json') for p in f.reads))
                root=w.output_for(case,'random11_21').as_posix()
                arrays={name:np.load(io.BytesIO(store[root+'/'+name+'.npy']),allow_pickle=False)
                    for name in ('model_sse','matched_reference_sse','valid_count')}
                totals=json.loads(store[root+'/point_totals.json'])
                for col,point in enumerate(totals):
                    for kind,array in arrays.items():
                        self.assertTrue(np.isclose(array[:,col].sum(),point[kind],
                            rtol=0 if kind=='valid_count' else 1e-12,atol=0 if kind=='valid_count' else 1e-8))
                self.assertEqual(list(store)[-1],root+'/complete.json')
                self.assertFalse(report['inference_or_count_selection']);self.assertFalse(report['future_read'])

    def test_missing_extra_or_unstarted_owner_facts_do_not_authorize_scoring(self):
        with remaining_fixture('eea_l0') as f:
            ledger=w.build_global_ledger('eea_l0',f.orders['orders'])
            for records in (f.receipts[:1],f.receipts+[dict(f.receipts[1])]):
                with self.assertRaises(ValueError):w.load_owner_metadata('eea_l0','random11_21',ledger,records,reader=f.owner_reader)
            bad=copy.deepcopy(f.receipts);bad[1]['state']='RUNNING'
            with self.assertRaisesRegex(ValueError,'publication facts'):
                w.load_owner_metadata('eea_l0','random11_21',ledger,bad,reader=f.owner_reader)
            bad=copy.deepcopy(f.receipts);bad[1]['task_id']='t999999'
            with self.assertRaisesRegex(ValueError,'completion differs'):
                w.load_owner_metadata('eea_l0','random11_21',ledger,bad,reader=f.owner_reader)

    def test_alias_chain_and_changed_external_count_rejected(self):
        for mutation in ('chain','count'):
            with self.subTest(mutation=mutation),remaining_fixture('webtris_l0') as f,fixtures.memory_output() as store:
                out=w.output_for('webtris_l0','random00_10').as_posix()
                if mutation=='chain':
                    rows=f.owner_documents[out+'/ledger.json']
                    owner=next(r for r in rows if r['coordinate_key']=='webtris_l0/uniform_random_01/k1')
                    owner['status']='exact_set_alias'
                else:f.owner_documents[out+'/point_totals.json'][0]['valid_count']+=1
                with self.assertRaises(ValueError),contextlib.redirect_stdout(io.StringIO()):run_remaining('webtris_l0',f)
                self.assertFalse(any(p.endswith('complete.json') for p in store))


if __name__=='__main__':unittest.main()
