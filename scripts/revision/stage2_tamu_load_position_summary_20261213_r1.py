"""Join six accepted TAMU validation summaries in memory, without rescoring.

The caller matches the reports to the original receipts and acceptance records.
Group reports contain prefix endpoints and pooled counts, not complete prefixes
or day-level arrays. The original worker checks remain necessary.
"""
import math

from scripts.revision import stage2_tamu_load_position_remaining_worker_20261213_r1 as pairs


pilot = pairs.pilot


def _reports(first, rest):
    groups = {}
    seen = {"t46115"}
    for r in rest:
        group, task = r["group"], r["scheduler_task_id"]
        if group in groups or group not in pairs.GROUPS or task in seen:
            raise ValueError("duplicate or unexpected TAMU group or task")
        groups[group] = r
        seen.add(task)
    if groups.keys() != pairs.GROUPS.keys():
        raise ValueError("all five TAMU budget pairs required")
    for r in [first, *(groups[g] for g in pairs.GROUPS)]:
        if r is first:
            wanted = pilot.expected("t46115","node005")
        else:
            wanted = pairs.expected(r["group"],r["scheduler_task_id"],r["node"])
        if (any(r.get(k) != v for k,v in wanted.items()) or not 0 < r["elapsed_seconds"] <= 3600
                or not 0 < r["peak_rss_kib"] <= 4096*1024):
            raise ValueError("different TAMU task, calendar, daily count or resource record")
        (pilot if r is first else pairs).check_counts(r)
        yield r


def _omissions(c, n, days):
    # Each day appears in exactly 13 of the 14 retained windows. Leaving the
    # last day out retains 91 days, not the 85 retained by omitting a week.
    values = c["omit_gain_mw2"]
    retained = [n*(pilot.DAYS-d) for d in days]
    recovered = math.fsum(x*m for x,m in zip(values,retained,strict=True))/(len(days)-1)
    if not math.isclose(recovered,c["gain_mw2"]*pilot.DAYS*n,rel_tol=1e-12,abs_tol=1e-8):
        raise ValueError("omissions do not reconstruct the original paired SSE difference")


def summarize(pilot_report, pair_reports):
    """Pair reports may arrive in any order. Positive gain favors the primary."""
    coords, aliases, sources, bus_axis = {}, {}, {}, {}
    for r in _reports(pilot_report,pair_reports):
        sources[r["group"]] = dict(task=r["scheduler_task_id"],node=r["node"])
        aliases.update(r["aliases"])
        for row in r["results"]:
            k, name = row["budget"], row["order_name"]
            if row["coordinate_key"] != f"{pilot.CASE}/{name}/k{k}" or (k,name) in coords:
                raise ValueError("duplicate or mislabeled TAMU budget coordinate")
            coords[k,name] = row
            endpoints = (zip(row["selected_rows"],row["selected_physical_ids"],strict=True) if r is pilot_report
                         else [(row["last_row"],row["last_bus_id"])])
            for idx,bus in endpoints:
                if bus_axis.setdefault(idx,bus) != bus:
                    raise ValueError("conflicting original row to BUS_I mapping")
    budgets = pilot.owners.BUDGETS
    if list(coords) != [(k,name) for k in budgets for name in pilot.ARMS]:
        raise ValueError("original 11-budget four-arm grid required")
    observed = [bus_axis[i] for i in sorted(bus_axis)]
    if any(a>=b for a,b in zip(observed,observed[1:])):
        raise ValueError("reported endpoints violate the original increasing BUS_I axis")

    points = []
    tally = {a:{v:dict(primary_wins=0,control_wins=0,ties=0,points_with_sign_flip=0)
                for v in pilot.VIEWS} for a in pilot.ARMS[1:]}
    days = pilot_report["segment_days"]
    by_key = {r["coordinate_key"]:r for r in coords.values()}
    for k in budgets:
        primary = coords[k,pilot.owners.PRIMARY]
        for name in pilot.ARMS[1:]:
            row = coords[k,name]
            owner = by_key[row["owner_key"]]
            for i,view in enumerate(pilot.VIEWS):
                ref, pt = primary["points"][view], row["points"][view]
                c = row["contrasts"][view]
                if view=="fixed_sentinel" and pt["matched_reference_sse"] != ref["matched_reference_sse"]:
                    raise ValueError("fixed unretained buses must share the training-mean loss")
                _omissions(c,pilot.DAY_N[i],days)
                gain = c["gain_mw2"]
                if owner is primary and (gain != 0 or any(c["omit_gain_mw2"])):
                    raise ValueError("primary alias cannot have an effect")
                if owner is not primary and owner is not row and c != owner["contrasts"][view]:
                    raise ValueError("alias contrasts differ from the direct owner")
                count = tally[name][view]
                count["primary_wins" if gain>0 else "control_wins" if gain<0 else "ties"] += 1
                count["points_with_sign_flip"] += int(bool(c["sign_flips"]))
                points.append(dict(budget=k,control=name,view=view,n=pt["n"],primary_rmse_mw=ref["rmse_mw"],
                                   control_rmse_mw=pt["rmse_mw"],gain_mw2=gain,owner=owner["order_name"],
                                   sign_flips=list(c["sign_flips"]),zero_ties=list(c["zero_ties"])))
    return dict(case=pilot.CASE,sources=sources,budgets=list(budgets),above_capacity_unavailable=5,
                primary_reuses=len(budgets),new_predictions=sum(r["status"]=="new_prediction" for r in coords.values()),
                distinct_owners=len(coords)-len(aliases),alias_count=len(aliases),aliases=aliases,
                paired_point_count=len(points),gain=pilot_report["gain"],daily_count=pilot_report["daily_count"],
                segment_days=days,segment_index_from=0,by_control=tally,points=points,
                scope="paired finite-window descriptions and omission sensitivity only",
                future_read=False,formal_inference_or_count_selection=False)
