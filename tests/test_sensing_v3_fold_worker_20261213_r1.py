"""Synthetic two-task storage contract. No real response or training-result file."""
from contextlib import contextmanager
from io import BytesIO
import json
from pathlib import PurePosixPath
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests.test_sensing_v3_fold_handoff_20261213_r1 import PLAN, TRAIN, inputs
import sensing_v3_fold_worker_20261213_r1 as worker


TRAINING = dict(cases=list(TRAIN.values()))


def setup_fold(panel, family):
    features, fit, held = inputs(panel, family)
    packet = dict(panel=panel, cases={
        case:dict(case_id=case, task_id=f't{i}', fit_task=TRAIN[case]['fit_task'],
                  features=fields, same_fit_variance=True, unavailable=[], scientific_acceptance=True,
                  main_record='synthetic/main', independent_record='synthetic/independent')
        for i,(case,fields) in enumerate(features.items(),1)})
    predict = worker.specification(PLAN,panel,family,'predict')
    score = worker.specification(PLAN,panel,family,'evaluate','t100')
    return packet, fit, held, predict, score


class FoldWorker(unittest.TestCase):
    def setUp(self):
        files, directories = {}, set()

        class MemoryPath(PurePosixPath):
            def mkdir(self, parents, exist_ok):
                if self in directories and not exist_ok:
                    raise FileExistsError(str(self))
                directories.add(self)

            def exists(self):
                return self in directories or self in files

            def read_bytes(self):
                if self not in files:
                    raise FileNotFoundError(2,'missing summary',str(self))
                return files[self]

            @contextmanager
            def open(self, mode):
                if mode != 'xb' or self.parent not in directories:
                    raise AssertionError('expected exclusive output in a prepared directory')
                if self in files:
                    raise FileExistsError(str(self))
                with BytesIO() as out:
                    yield out
                    files[self] = out.getvalue()

        self.local = MemoryPath
        resource = SimpleNamespace(RUSAGE_SELF=0,getrusage=lambda _:SimpleNamespace(ru_maxrss=120000))
        for p in (patch.dict(sys.modules,resource=resource), patch.object(worker,'Path',self.local),
                  patch.object(worker,'RUNTIME',dict(python=sys.version.split()[0],numpy=worker.np.__version__))):
            p.start()
            self.addCleanup(p.stop)

    def supply(self, spec, sources):
        self.assertEqual(set(sources),set(spec['response_inputs']))
        for case, reports in sources.items():
            for task, report in reports.items():
                path = self.local(spec['response_inputs'][case][task])
                path.parent.mkdir(parents=True,exist_ok=True)
                worker._publish(path,report)

    def test_separate_task_publications_and_exclusive_outputs(self):
        packet, fit, held, predict, score = setup_fold('operational','EPA')
        self.supply(predict,fit)  # no held source files yet
        forecast = worker.execute(PLAN,TRAINING,packet,predict,'t100','node002')
        self.assertEqual(forecast['state'],worker.STATE['predict'])
        first = self.local(predict['artifact']).read_bytes()
        with self.assertRaises(FileExistsError):
            worker.execute(PLAN,TRAINING,packet,predict,'t111','node002')
        self.assertEqual(self.local(predict['artifact']).read_bytes(),first)
        self.supply(score,held)
        with patch.object(worker.route,'predict_pair',side_effect=AssertionError('refit')):
            result = worker.execute(PLAN,TRAINING,packet,score,'t101','node003')
        self.assertFalse(result['scientific_acceptance'])
        self.assertEqual(result['spec']['prediction_task'],'t100')
        detail = json.loads(self.local(score['artifact']).read_bytes())
        self.assertEqual(set(detail['held_tasks']),set(held))
        self.assertEqual(set(detail['views']),{'all_network','fixed_sentinel'})

    def test_missing_or_changed_forecast_stops_before_held_read(self):
        packet, fit, _, predict, score = setup_fold('with_synthetic','TAMU')
        with self.assertRaises(FileNotFoundError) as err:
            worker.execute(PLAN,TRAINING,packet,score,'t101','node001')
        self.assertEqual(err.exception.filename,predict['complete'])
        self.supply(predict,fit)
        worker.execute(PLAN,TRAINING,packet,predict,'t100','node001')
        with self.assertRaisesRegex(ValueError,'preceding'):
            worker.execute(PLAN,TRAINING,packet,dict(score,prediction_task='t105'),'t101','node001')
        packet['cases']['epa_88101_L1']['features']['s_tr'] += 1
        with self.assertRaisesRegex(ValueError,'preceding'):
            worker.execute(PLAN,TRAINING,packet,score,'t101','node001')
        self.assertFalse(self.local(score['output']).exists())

    def test_candidate_cannot_trigger_response_reads(self):
        packet, _, _, predict, _ = setup_fold('operational','WebTRIS')
        packet['cases']['eea_germany_L0']['scientific_acceptance'] = False
        with self.assertRaisesRegex(ValueError,'accepted training'):
            worker.execute(PLAN,TRAINING,packet,predict,'t100','node001')
        self.assertFalse(self.local(predict['output']).exists())
        with self.assertRaisesRegex(ValueError,'requires'):
            worker.specification(PLAN,'operational','WebTRIS','evaluate')
