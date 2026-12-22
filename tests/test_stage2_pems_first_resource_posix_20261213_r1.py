"""Check the actual Windows-to-Linux profile argument without contacting a scheduler."""
from pathlib import PureWindowsPath
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from scripts.revision import stage2_pems_l1_ordinary_scheduleurm_coordinator_20261030 as coordinator


class FirstProfilePath(TestCase):
    def test_first_exit_probe_uses_the_linux_worker_path(self):
        first = dict(scheduler_task_id="t900",signature="pilot",decoder_id="train_only_sample_lmmse",
                     start=0,stop=54,command="pilot-command")
        task = dict(id="t900",signature="pilot",node="node003",status="done",
                    exit_status_path="/tmp/scheduleurm_exit_t900_test",exit_status_token="example")
        records=SimpleNamespace(exact_queue_records=Mock(return_value={"t900":task}))
        transport=Mock()
        access=SimpleNamespace(transport=transport,KeyObservationSession=Mock())
        access.KeyObservationSession.return_value.__enter__=Mock(return_value=Mock())
        access.KeyObservationSession.return_value.__exit__=Mock(return_value=False)
        order={"output_directory":"/home/example/project/validation"}
        with patch.object(coordinator,"descriptions",return_value={"shards":[first]}), \
                patch.object(coordinator,"load",return_value=first),patch.object(coordinator,"save"), \
                patch.object(coordinator,"interfaces",return_value=(access,records)), \
                patch.object(coordinator,"Path",PureWindowsPath), \
                patch.object(coordinator,"retained",return_value={"resource_observation":{}}), \
                patch.object(coordinator,"validate_first_observation"):
            response=coordinator.observe_first(order,{})
        self.assertEqual(transport.python_command.call_count,1)
        source,node,_,profile=transport.python_command.call_args.args
        self.assertEqual((source,node),(coordinator.FIRST_EXIT_SOURCE,"node003"))
        self.assertEqual(profile,"/home/example/project/validation/shards/train_only_sample_lmmse__r0000_0054/resource.json")
        self.assertFalse(response["remaining_original_shards_may_be_submitted"])
