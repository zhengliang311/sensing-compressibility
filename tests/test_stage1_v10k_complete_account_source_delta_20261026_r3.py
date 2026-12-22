"""FIRST source-delta contracts: complete supported concurrency and same size stop."""
import ast
from contextlib import redirect_stdout
import io
import json
from pathlib import Path, PurePosixPath
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

LOCAL=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(LOCAL/"scripts/revision"))
import stage1_v10k_complete_account_source_20261026_r3 as scope


def capture(count):
    class MemoryPath:
        def __init__(self,*parts):self.path=PurePosixPath(*map(str,parts))
        def __truediv__(self,name):return MemoryPath(self.path/name)
        @property
        def name(self):return self.path.name
        def stat(self):return SimpleNamespace(st_uid=1004)
        def exists(self):return True
        def iterdir(self):
            if str(self.path)=="/proc":return [MemoryPath("/proc",str(pid)) for pid in range(1000,1000+count)]
            if self.path.name=="task":return [self/str(self.path.parent.name)]
            raise AssertionError("no other directory scan")
        def read_text(self):
            if str(self.path)=="/proc/self/mountinfo" or self.path.name=="cgroup":return ""
            if self.path.name!="stat":raise AssertionError("only existing process metadata may be read")
            pid=int(self.path.parent.name);fields=["0"]*22
            fields[0]="S";fields[1]="1";fields[2]=str(pid);fields[3]=str(pid);fields[17]="1";fields[19]="1"
            return str(pid)+" (worker) "+" ".join(fields)
    modules=dict(pathlib=SimpleNamespace(Path=MemoryPath,PurePosixPath=PurePosixPath),
        os=SimpleNamespace(getuid=lambda:1004,getgid=lambda:1008,getpid=lambda:99999,getppid=lambda:1,
            sched_getaffinity=lambda pid:{0,1},readlink=lambda path:"/original/path",sysconf=lambda name:100),
        socket=SimpleNamespace(gethostname=lambda:"node001"),time=SimpleNamespace(time=lambda:100))
    output=io.StringIO()
    with patch.dict(sys.modules,modules),patch.object(sys,"argv",["capture","node001","-1"]),redirect_stdout(output):
        try:exec(compile(scope.ACCOUNT_SOURCE,"complete_account_source_r3","exec"),{})
        except SystemExit as exc:
            if exc.code!=0:raise AssertionError("complete synthetic account must exit0")
    return output.getvalue()


class FirstCompleteAccountSourceDelta(unittest.TestCase):
    def test_exact_two_source_changes_and_unchanged_complete_metadata_bounds(self):
        original=scope.recorded.ACCOUNT_BOUND_SOURCE
        self.assertEqual(scope.ACCOUNT_SOURCE,original.replace(scope.REMOVED_LIMIT,"").replace(scope.OLD_SERIALIZER,scope.COMPACT_SERIALIZER))
        self.assertNotIn("len(report['processes'])>256",scope.ACCOUNT_SOURCE)
        self.assertIn("if len(tids)>4096",scope.ACCOUNT_SOURCE)
        self.assertIn("if len(value)>256",scope.ACCOUNT_SOURCE)
        self.assertIn("if len(encoded)>524288",scope.ACCOUNT_SOURCE)
        self.assertIn("environment_read=False",scope.ACCOUNT_SOURCE)
        self.assertNotIn("/environ",scope.ACCOUNT_SOURCE)
        self.assertEqual(scope.ACCOUNT_STDOUT_LIMIT,524288)
        for source in (scope.ACCOUNT_SOURCE,Path(scope.__file__).read_bytes(),Path(__file__).read_bytes()):ast.parse(source,feature_version=(3,10))

    def test_more_than256_processes_are_complete_and_same512kib_guard_still_stops(self):
        body=capture(300);report=json.loads(body)
        self.assertEqual(report["schema"],"stage1_passive_own_account_cpu_bound_v2")
        self.assertTrue(report["observation_complete"])
        self.assertEqual(report["errors"],[])
        self.assertEqual([row["pid"] for row in report["processes"]],list(range(1000,1300)))
        self.assertTrue(all(row["thread_affinity_complete"] and row["thread_affinity_count"]==1 for row in report["processes"]))
        self.assertFalse(report["environment_read"])
        self.assertLess(len(body.encode()),scope.ACCOUNT_STDOUT_LIMIT)
        with self.assertRaisesRegex(RuntimeError,"passive resource JSON exceeds512KiB metadata bound"):
            capture(1500)


if __name__=="__main__":unittest.main()
