"""Design only: fixed 255-site reference call brackets and bounded stream reduction.

No file edits, launch or compilation. One COMM_SELF process and one executing
thread. A later, independently reviewed parent must drain child stdout live,
route S255 lines to one reducer per existing setup/solve bracket, and preserve
the last snapshot if the child stops. Archive the bounded aggregate, not the
event stream. A flush is not proof of delivery or of progress inside a call.
Site labels alone do not identify an active backend, shift value or iteration.
"""
import re


# Original line IDs are unique across these three t30952 translation units.
SITES = {
    23: ("stsolve.c", "STApply_Generic", "STMatSolve"),
    27: ("stsolve.c", "STApply_Generic", "STMatSolve"),
    125: ("sinvert.c", "STSetUp_Sinvert", "KSPSetUp"),
    159: ("sinvert.c", "STSetShift_Sinvert", "KSPSetUp"),
    354: ("ks-slice.c", "EPSSliceGetEPS", "EPSSetUp"),
    384: ("ks-slice.c", "EPSSliceGetInertia", "STSetShift"),
    388: ("ks-slice.c", "EPSSliceGetInertia", "MatGetInertia"),
    519: ("ks-slice.c", "EPSSetUp_KrylovSchur_Slice", "STSetUp"),
    522: ("ks-slice.c", "EPSSetUp_KrylovSchur_Slice", "EPSSliceGetInertia"),
    539: ("ks-slice.c", "EPSSetUp_KrylovSchur_Slice", "EPSSliceGetInertia"),
    570: ("ks-slice.c", "EPSSetUp_KrylovSchur_Slice", "EPSSliceGetInertia"),
    947: ("ks-slice.c", "EPSExtractShift", "EPSSliceGetInertia"),
    954: ("ks-slice.c", "EPSExtractShift", "EPSSliceGetInertia"),
    1013: ("ks-slice.c", "EPSKrylovSchur_Slice", "STGetOperator"),
    1014: ("ks-slice.c", "EPSKrylovSchur_Slice", "BVMatLanczos"),
    1042: ("ks-slice.c", "EPSKrylovSchur_Slice", "DSSolve"),
    1046: ("ks-slice.c", "EPSKrylovSchur_Slice", "DSSolve"),
    1325: ("ks-slice.c", "EPSStoreEigenpairs", "STApply"),
    1427: ("ks-slice.c", "EPSSolve_KrylovSchur_Slice", "EPSSolve_KrylovSchur_Slice"),
    1495: ("ks-slice.c", "EPSSolve_KrylovSchur_Slice", "EPSKrylovSchur_Slice"),
    1509: ("ks-slice.c", "EPSSolve_KrylovSchur_Slice", "EPSExtractShift"),
}

# For review only. In a separately authorized copy this would precede headers
# in the three translation units. Clock/stream failure invalidates measurement.
PRELUDE = r"""
#if !defined(_POSIX_C_SOURCE) || _POSIX_C_SOURCE < 200809L
#undef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif
#include <stdio.h>
#include <time.h>
static unsigned long long scomp255attempts;
static int scomp255failed;
static long long scomp255ns(void)
{
  struct timespec t;
  if (clock_gettime(CLOCK_MONOTONIC,&t)) return -1;
  return 1000000000LL*t.tv_sec+t.tv_nsec;
}
"""


def proposed_preludes():
    """Per-unit sticky status, independent of stdout and solver ierr.

    A future reviewed caller would read (attempts, failed) from all three
    functions on each side of one phase. Export/linkage, actual reads, drain
    and interrupted delivery require separate review and measurement.
    """
    return {name:PRELUDE+f"""
int scomp255status_{name[:-2].replace("-","_")}(unsigned long long *attempts)
{{
  *attempts=scomp255attempts;
  return scomp255failed;
}}
""" for name in sorted({row[0] for row in SITES.values()})}


def design(observed):
    """Return deltas for exact observed statements only, not a source patcher."""
    if (observed["build_task"],observed["state"])!=("t30952","STATIC_CALL_SITES_ONLY"):
        raise ValueError("original call-site capture required")
    result = {}
    for path,source in observed["items"].items():
        file = path.rsplit("/",1)[-1]
        for line,owner,text in source.get("rows",()):
            if line not in SITES or SITES[line][0]!=file:
                continue
            _,decl,call = SITES[line]
            if (owner!=decl or line in result or source["state"]!="observed" or not re.fullmatch(
                    r"ierr = "+call+r"\([^;]*\);CHKERRQ\(ierr\);",text)):
                raise ValueError(f"call site differs: {file}:{line}")
            statement = text.split("CHKERRQ")[0]
            # Flush the entry before taking the start timestamp. Never move
            # CHKERRQ before logging a returned error, or evaluate a call twice.
            replacement = f"""do {{
  long long s255enter=scomp255ns(),s255start,s255stop;
  if (!scomp255failed) {{
    ++scomp255attempts;
    if (fprintf(stdout,"S255 E {line} %lld\\n",s255enter)<0 || fflush(stdout)!=0) scomp255failed=1;
  }}
  s255start=scomp255ns();
  {statement}
  s255stop=scomp255ns();
  if (!scomp255failed) {{
    ++scomp255attempts;
    if (fprintf(stdout,"S255 R {line} %lld %lld %lld %d\\n",s255enter,s255start,s255stop,(int)ierr)<0 || fflush(stdout)!=0) scomp255failed=1;
  }}
  CHKERRQ(ierr);
}} while (0);"""
            result[line] = dict(path=path,owner=owner,match=text,proposed=replacement)
    if set(result)!=set(SITES):
        raise ValueError("missing observed call site")
    return result


class PhaseTrace:
    """Incremental accounting. Only immediate child call spans subtract.

    Residual time includes tracing overhead and uninstrumented calls. It is
    not a Lanczos estimate. PETSc counters remain independent diagnostics.
    """
    def __init__(self, phase):
        if phase not in ("setup","solve"):
            raise ValueError("one original phase required")
        self.phase = phase
        self.pending = []
        self.totals = {}
        self.received = {unit:0 for unit,_,_ in SITES.values()}
        self.last_ns = -1

    def feed(self, line):
        tag,kind,site,entry,*end = line.split()
        site,entry = int(site),int(entry)
        if tag!="S255" or site not in SITES or entry<0:
            raise ValueError("unknown site or failed clock")
        if kind=="E":
            if end or entry<self.last_ns or len(self.pending)>=64:
                raise ValueError("invalid entry order or depth")
            self.pending.append(dict(site=site,entry_ns=entry,child_ns=0,first_child=None))
            self.received[SITES[site][0]] += 1
            self.last_ns = entry
            return
        if kind!="R" or not self.pending or len(end)!=3:
            raise ValueError("no matching entry")
        start,stop,error = map(int,end)
        current = self.pending[-1]
        first = current["first_child"]
        if ((current["site"],current["entry_ns"])!=(site,entry)
                or not entry<=start<=stop or stop<self.last_ns
                or (first is not None and start>first)):
            raise ValueError("wrong pair or impossible containment")
        self.last_ns = stop
        self.received[SITES[site][0]] += 1
        self.pending.pop()
        duration = stop-start
        parent = self.pending[-1] if self.pending else None
        if parent:
            parent["child_ns"] += duration
            if parent["first_child"] is None:
                parent["first_child"] = entry
        key = (parent["site"] if parent else None,site)
        item = self.totals.setdefault(key,dict(parent=key[0],site=site,returned=0,failures=0,first_ierr=None,
                                              inclusive_ns=0,excluding_traced_children_ns=0))
        item["returned"] += 1
        item["failures"] += int(error!=0)
        if error and item["first_ierr"] is None:
            item["first_ierr"] = error
        item["inclusive_ns"] += duration
        item["excluding_traced_children_ns"] += duration-current["child_ns"]

    def summary(self, wall_ns=None, *, before=None, after=None):
        """Without enclosing wall and independently read counters, report partial observations only."""
        rows = [dict(r) for r in self.totals.values()]
        covered = sum(r["excluding_traced_children_ns"] for r in rows)
        if wall_ns is not None and (self.pending or wall_ns<covered):
            raise ValueError("incomplete or inconsistent outer bracket")
        if wall_ns is not None:
            if not before or not after or set(before)!=set(self.received) or set(after)!=set(self.received):
                raise ValueError("all three independent writer statuses required")
            for unit,n in self.received.items():
                a,bad = before[unit]
                b,failed = after[unit]
                if bad or failed or b-a!=n:
                    raise ValueError("writer failure or incomplete delivery: "+unit)
        unmatched = [dict(site=r["site"],entry_ns=r["entry_ns"]) for r in self.pending]
        inertia = [r for r in rows if r["site"]==388]
        return dict(phase=self.phase,by_parent=rows,unmatched_entries=unmatched,
                    writer_counts_reconciled=wall_ns is not None,received_by_unit=dict(self.received),
                    returned_span_union_ns=covered,
                    outside_traced_calls_ns=None if wall_ns is None else wall_ns-covered,
                    returned_inertia_ns=sum(r["inclusive_ns"] for r in inertia) if inertia else None,
                    failed_returns=sum(r["failures"] for r in rows))
