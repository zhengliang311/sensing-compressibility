"""First RAM contract for the newly observed CPU-policy refusal delta only."""
import importlib.util
from pathlib import Path
import sys
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "scripts/revision/prepare_submit_stage1b_epa_source_semantics_once_20261022_r1.py"
spec = importlib.util.spec_from_file_location("epa_cpu_policy_delta_new", SOURCE)
controller = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = controller
spec.loader.exec_module(controller)


class NewCpuPolicyDelta(unittest.TestCase):
    def test_only_two_cpu_policy_options_differ_from_original_prepared_tasks(self):
        prepared = controller.load("prepared")
        for old in prepared["tasks"]:
            current = controller.description(old["key"], prepared["allowed_nodes"])
            self.assertEqual({key: value for key, value in current.items() if key != "argv"},
                             {key: value for key, value in old.items() if key != "argv"})
            argv = list(current["argv"])
            self.assertEqual(argv.count("--allow-cpu-training"), 1)
            argv.remove("--allow-cpu-training")
            position = argv.index("--cpu-training-justification")
            self.assertEqual(argv[position + 1], "CPU-only ZIP source metadata and integer GMT coverage diagnostic; no model training.")
            del argv[position:position + 2]
            self.assertEqual(argv, old["argv"])


if __name__ == "__main__":
    unittest.main()
