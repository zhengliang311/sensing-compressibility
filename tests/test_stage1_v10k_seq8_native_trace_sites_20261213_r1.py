"""In-memory C snippets only; never invoke the observer entry point or a transport."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import observe_stage1_v10k_seq8_native_trace_sites_once_20261213_r1 as m


def capture(files):
    class MemoryPath:
        def __init__(self,root):
            if root!=m.ROOT:
                raise AssertionError(root)
            self.root=root
        def __str__(self):
            return self.root
        def __truediv__(self,name):
            if name not in m.TARGETS:
                raise AssertionError(name)
            return SimpleNamespace(is_file=lambda:name in files,open=lambda mode:io.BytesIO(files[name]))
    output=io.StringIO()
    with patch("socket.gethostname",return_value="node003"),patch("os.getuid",return_value=1004,create=True), \
         patch("os.getgid",return_value=1008,create=True),patch("pathlib.Path",MemoryPath),redirect_stdout(output):
        exec(m.SOURCE,{})
    return json.loads(output.getvalue())


class TraceMetadata(unittest.TestCase):
    def test_registration_entry_and_flush_context(self):
        reply=capture({"plog.c":b"PetscErrorCode PetscLogTraceBegin(FILE *fp)\n{\n PetscLogSet(PetscLogEventBeginTrace, PetscLogEventEndTrace);\n}\n",
                       "utils/eventlog.c":b"PetscErrorCode PetscLogEventBeginTrace(int e)\n{\n PetscTime(&t);\n fprintf(f, msg);\n fflush(f);\n}\nPetscErrorCode Other(void)\n{\n fflush(other);\n}\n"})
        result=m.qualify(reply)
        self.assertEqual([r[0] for r in result["items"]["utils/eventlog.c"]["rows"]],[1,3,4,5])
        self.assertEqual(result["items"]["plog.c"]["rows"][-1][1],"PetscLogTraceBegin")
        self.assertEqual(result["missing_or_truncated"],["utils/logtrace.c"])
        self.assertFalse(result["trace_delivery_verified"])

    def test_unavailable_or_too_many_hits_not_negative_evidence(self):
        result=m.qualify(capture({"plog.c":b"PetscLogSet(a,b);\n"*37,
                                  "utils/eventlog.c":b"x"*262145, "utils/logtrace.c":b"/* nothing */\n"}))
        self.assertEqual(set(result["missing_or_truncated"]),{"plog.c","utils/eventlog.c"})
        self.assertEqual(len(result["items"]["plog.c"]["rows"]),36)
        self.assertEqual(result["items"]["utils/logtrace.c"]["rows"],[])
        self.assertFalse(result["runtime_verified"])

    def test_reject_changed_source_or_partial_capture(self):
        report=capture({"plog.c":b"PetscLogSet(a,b);\n"})
        with self.assertRaisesRegex(ValueError,"scope"):
            m.qualify(dict(report,root="another build"))
        report["items"]["plog.c"]["rows"].clear()
        with self.assertRaisesRegex(ValueError,"incomplete"):
            m.qualify(report)
