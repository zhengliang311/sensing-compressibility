"""EPA deterministic placement contrasts: paired daily model SSE before inference.

The caller supplies one reviewed expansion and checks the original daily counts
of every source against counts. Column order: all_network, fixed_sentinel.
No division by observation counts, resampling, I/O or selection here.
"""
import numpy as np


PRIMARY = "multilayer_informed_primary"
VIEWS = ("all_network", "fixed_sentinel")
ARMS = ("physical_degree", "spatial_coverage", "physical_only_QR")
GRID = {"L1__full_training": (2,4,8,11,15,23,32,38,47,53,63),
        "L2__full_training": (6,16,31,47,62,94,136,156,204,218,272)}
TOTALS = {"L1__full_training": (628980,110248), "L2__full_training": (2561885,328882)}
FAMILIES = {"random": tuple(f"random{i:02d}" for i in range(99)), "leverage": ("leverage",)}
RATES = (5,10,20,30)


def _index(mapping, arms, budgets):
    case = mapping["case"]
    pairs,primary = {},{}
    used = set()
    for row in mapping["ledger"]:
        arm,k,p,priority = (row[key] for key in ("arm","original_budget","nominal_percent","priority"))
        key = arm,k,p,priority
        m,c = row["primary_fault_owner"],row["control_fault_owner"]
        if (key in pairs or row["control_key"]!=f"{case}/{arm}/k{k:04d}/{priority}/p{p}/sample_lmmse"
                or row["primary_normal"]!=f"{case}/{PRIMARY}/k{k}" or row["control_normal"]!=f"{case}/{arm}/k{k}"
                or row["failed_count"]!=(k*p+99)//100 or row["full_set_alias"]!=(k==budgets[-1])
                or (row["weight_numerator"],row["weight_denominator"])!=(1,1 if priority=="leverage" else 99)):
            raise ValueError("duplicate or invalid nominal condition, source or weight")
        if k==budgets[-1] and m!=c:
            raise ValueError("full-set outage sources differ")
        if (primary.setdefault((k,p,priority),m)!=m or mapping["owners"][m]["source"]!="primary"):
            raise ValueError("different primary assignment across arms")
        if k!=budgets[-1]:
            owner = mapping["owners"][c]
            if (owner["source"] not in ("placement_pilot","new") or owner["original_budget"]!=k
                    or len(owner["failed_rows"])!=row["failed_count"]):
                raise ValueError("different budget or control fault owner")
        pairs[key] = (m,c)
        used.update((m,c))
    size = len(arms)*len(budgets)*400
    if len(pairs)!=size or mapping["nominal_conditions"]!=size or used!=set(mapping["owners"]):
        raise ValueError("incomplete nominal grid or fault owners")
    return pairs


def assemble(mapping, normal, faults, counts):
    """One row per arm, ascending budget, family and nominal percentage.

    Repeated counts point to the first equivalent percentage in that family.
    Each resulting row carries both views for the two planned effects. Keep
    full-set rows separate from the 1600 nominal nonstructural comparisons.
    """
    case = mapping["case"]
    if (case not in GRID or mapping["method"]!="sample_lmmse" or tuple(mapping["views"])!=VIEWS
            or mapping["future_read"] is not False):
        raise ValueError("expected a single original deterministic EPA map")
    budgets = GRID[case]
    arms = ARMS if case=="L1__full_training" else ARMS[:2]
    if (counts.shape!=(365,2) or counts.dtype.kind not in "iu" or np.any(counts<0)
            or np.any(counts[:,1]>counts[:,0]) or tuple(counts.sum(axis=0))!=TOTALS[case]):
        raise ValueError("wrong daily denominators or case totals")
    zero = counts==0
    expected = {f"{case}/{a}/k{k}" for a in (PRIMARY,*arms) for k in budgets}
    if set(normal)!=expected or set(mapping["normal"])!=expected or set(faults)!=set(mapping["owners"]):
        raise ValueError("normal keys or unique fault sources differ")
    for source in (normal,faults):
        for name,x in source.items():
            if (x.shape!=counts.shape or x.dtype!=np.float64 or not np.isfinite(x).all()
                    or np.any(x<0) or np.any(x[zero]!=0)):
                raise ValueError("invalid daily model SSE: "+name)

    pairs = _index(mapping,arms,budgets)
    means = {}
    def daily(keys):
        if len(keys)==1:
            return faults[keys[0]]
        if keys not in means:
            # Nominal draw order, with every duplicate owner contributing again.
            total = np.zeros((365,2),dtype=np.float64)
            for key in keys:
                total += faults[key]
            means[keys] = total/99
        return means[keys]

    result = []
    for arm in arms:
        for k in budgets:
            main,other = f"{case}/{PRIMARY}/k{k}",f"{case}/{arm}/k{k}"
            structural = k==budgets[-1]
            if structural and (mapping["normal"][main]!=mapping["normal"][other]
                               or not np.array_equal(normal[main],normal[other])):
                raise ValueError("full-set normal sources or values differ")
            for family,priorities in FAMILIES.items():
                first = {}
                for p in RATES:
                    n = (k*p+99)//100
                    try:
                        owners = tuple(pairs[arm,k,p,q] for q in priorities)
                    except KeyError as exc:
                        raise ValueError("missing paired nominal priority") from exc
                    origin,keys = first.setdefault(n,(p,owners))
                    if keys!=owners:
                        raise ValueError("same failure count has different paired sources")
                    left,right = zip(*owners)
                    mf,cf = daily(left),daily(right)
                    if structural and not np.array_equal(mf,cf):
                        raise ValueError("full-set outage values differ")
                    result.append(dict(case=case,arm=arm,budget=k,family=family,percent=p,failed_count=n,
                                       structural=structural,alias_of=None if origin==p else origin,
                                       m0=normal[main],c0=normal[other],mf=mf,cf=cf))
    return result
