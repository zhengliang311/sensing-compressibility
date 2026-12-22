"""First pure checks of the narrow GPU-observation inference patch, applied in memory."""

import ast
from pathlib import Path
import re
import unittest


REPO = Path(__file__).resolve().parents[1]
PATCH = REPO / "patches/scheduleurm_gpu_visibility_probe_20261015.patch"
INSTALLED = Path(
    r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\venv\Lib\site-packages\scheduleurm"
)


def patched_gate_functions():
    lines = PATCH.read_text(encoding="utf-8").splitlines()
    relative = next(line[6:] for line in lines if line.startswith("--- a/"))
    original = (INSTALLED / relative).read_text(encoding="utf-8").splitlines()
    hunk_index = next(i for i, line in enumerate(lines) if line.startswith("@@"))
    match = re.fullmatch(r"@@ -(\d+),(\d+) \+(\d+),(\d+) @@", lines[hunk_index])
    if match is None:
        raise AssertionError("Invalid exact patch hunk")
    start, old_count, _, new_count = map(int, match.groups())
    body = lines[hunk_index + 1:]
    before = [line[1:] for line in body if line[:1] in (" ", "-")]
    after = [line[1:] for line in body if line[:1] in (" ", "+")]
    if len(before) != old_count or len(after) != new_count:
        raise AssertionError("Patch hunk counts differ from the declared counts")
    if original[start - 1:start - 1 + old_count] != before:
        raise AssertionError("Installed gate source changed; review before installation")
    revised = original[:start - 1] + after + original[start - 1 + old_count:]
    tree = ast.parse("\n".join(revised), filename=relative)
    selected_names = {"task_capability_text", "task_gpu_capability", "node_gpu_task_block_reason"}
    selected = [node for node in tree.body
                if isinstance(node, ast.FunctionDef) and node.name in selected_names]
    if {node.name for node in selected} != selected_names:
        raise AssertionError("Required installed gate functions were not found")
    namespace = {}
    exec(compile(ast.Module(body=selected, type_ignores=[]), relative, "exec"), namespace)
    return namespace


GATES = patched_gate_functions()
PROBE = {
    "cmd": '/project/bin/python -c \'import torch; a=torch.cuda.is_available(); '
           'n=torch.cuda.device_count(); print("node007_gpu_software_visibility_only")\'',
    "est_vram_mb": 512,
}


class GpuVisibilityProbePatchTests(unittest.TestCase):
    def test_this_visibility_probe_requires_only_cuda_allocation(self):
        self.assertEqual(GATES["task_gpu_capability"](PROBE), "cuda")
        # Classification does not rely on the project, node, task ID or signature.
        other_names = dict(PROBE, project="another-project", require_node="another-node")
        self.assertEqual(GATES["task_gpu_capability"](other_names), "cuda")

    def test_ordinary_torch_tasks_keep_the_torch_cuda_requirement(self):
        for task in (
            {"cmd": "python train_torch.py"},
            {"cmd": "python train_torch.py", "description": "gpu_software_visibility_only"},
            {"cmd": "import torch; torch.cuda.is_available(); gpu_software_visibility_only"},
        ):
            with self.subTest(task=task):
                self.assertEqual(GATES["task_gpu_capability"](task), "torch_cuda")

    def test_ordinary_jax_tasks_keep_the_jax_cuda_requirement(self):
        self.assertEqual(GATES["task_gpu_capability"]({"cmd": "python -m jax_experiments.train"}),
                         "jax_cuda")

    def test_cuda_node_admits_the_probe_but_keeps_other_gpu_policies(self):
        gate = GATES["node_gpu_task_block_reason"]
        cuda_node = {"capabilities": ["cpu", "cuda"]}
        self.assertIsNone(gate(PROBE, "node007", cuda_node))
        self.assertEqual(gate({"cmd": "python train_torch.py", "est_vram_mb": 512},
                              "node007", cuda_node),
                         "gpu capability block: need torch_cuda")
        self.assertEqual(gate(PROBE, "node007", {"capabilities": ["cpu"]}),
                         "gpu capability block: need cuda")
        self.assertEqual(gate(dict(PROBE, project="held"), "node007",
                              dict(cuda_node, blocked_gpu_projects=["held"])),
                         "gpu-policy block: project held is reserved off this node")


if __name__ == "__main__":
    unittest.main()
