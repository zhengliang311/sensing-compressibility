"""First RAM contracts for new solver arguments and selected closure metadata."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / "scripts/revision/resolve_tamu_py311_reader_glibc217_once_20261023_r1.py"
spec = importlib.util.spec_from_file_location("tamu_reader_resolution_new", PATH)
entry = importlib.util.module_from_spec(spec); sys.modules[spec.name] = entry; spec.loader.exec_module(entry)
namespace = {"__name__": "first_new_ram_contract"}
with patch.dict(sys.modules, {"pwd": types.ModuleType("pwd")}):
    exec(compile(entry.SOURCE, "<new-resolution-ram>", "exec"), namespace)


def fixture():
    versions = dict(namespace["WANTED"], **{"python-dateutil": "2.9.0", "six": "1.17.0", "python_abi": "3.11"})
    fetched = []
    for name, version in versions.items():
        subdir = "noarch" if name in ("python-dateutil", "six", "python_abi") else "linux-64"
        depends = {"python": ["__glibc >=2.17,<3"], "pandas": ["python", "numpy >=1.26", "python-dateutil >=2.8"],
            "numpy": ["python", "python_abi 3.11.* *_cp311"], "scipy": ["python", "numpy <2.7"],
            "python-dateutil": ["python", "six >=1.5"]}.get(name, [])
        fetched.append(dict(name=name, version=version, build="test_0", subdir=subdir,
            url="https://conda.anaconda.org/conda-forge/" + subdir + "/" + name + ".conda", depends=depends, size=123,
            sha256="not-a-new-hash-not-returned", files=["not-a-returned-filelist"]))
    linked = [dict(name=row["name"], version=row["version"], build_string=row["build"]) for row in fetched]
    return dict(success=True, actions=dict(LINK=linked, FETCH=fetched, PREFIX=str(namespace["PREFIX"])))


class FirstNewResolutionContracts(unittest.TestCase):
    def test_frozen_dryrun_arguments_and_cross_host_environment(self):
        argv = namespace["solver_argv"]()
        for flag in ("create", "--dry-run", "--json", "--no-default-packages", "--override-channels"):
            self.assertIn(flag, argv)
        for name, version in namespace["WANTED"].items():
            self.assertIn(name + "=" + version, argv)
        self.assertEqual(argv[argv.index("--channel") + 1], "https://conda.anaconda.org/conda-forge")
        environment = namespace["solver_environment"](dict(GPU2_PASSWORD="synthetic-removed", CONDA_OVERRIDE_GLIBC="2.39", CONDA_OVERRIDE_ARCHSPEC="x86_64_v4", CONDA_OVERRIDE_CUDA="12.8"))
        self.assertEqual({key: environment[key] for key in namespace["OVERRIDES"]}, namespace["OVERRIDES"])
        self.assertEqual(environment["CONDA_PKGS_DIRS"], str(namespace["PKGS"]))
        self.assertFalse(set(namespace["PASSWORDS"]).intersection(environment))

    def test_small_complete_closure_is_exact_without_hashes_or_filelists(self):
        raw = fixture(); rows = namespace["closure_summary"](raw)
        self.assertEqual(len(rows), 7)
        self.assertTrue(all(set(row) == {"name", "version", "build", "subdir", "url", "dependencies", "bytes"} for row in rows))
        mismatch = deepcopy(raw); mismatch["actions"]["FETCH"].pop()
        with self.assertRaises(RuntimeError): namespace["closure_summary"](mismatch)
        incomplete = deepcopy(raw)
        for section in ("LINK", "FETCH"):
            incomplete["actions"][section] = [row for row in incomplete["actions"][section] if row["name"] != "python-dateutil"]
        with self.assertRaises(RuntimeError): namespace["closure_summary"](incomplete)


if __name__ == "__main__":
    unittest.main()
