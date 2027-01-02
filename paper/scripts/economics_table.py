"""Unit assumptions and per-1,000-site scenarios shared by Figure 5 and Table S8."""
from importlib.util import module_from_spec, spec_from_file_location
import re
import sys

from ledger import ROOT
from score_tables import grid, note, write_table

PLANNED, LIFETIME = 1000, 10
RETENTION = tuple(i / 5 for i in range(1, 5))
CLASSES = {"loop": "Traffic inductive loop", "pmu": "Grid PMU",
           "aqs": r"Regulatory PM$_{2.5}$ monitor"}


def unit_assumptions():
    # Execute the standalone dataclasses module without importing the package initializer.
    spec = spec_from_file_location("sensor_units", ROOT / "sensingcompress" / "economics.py")
    module = module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    # Only the reference intervals come from the prose. Its older example centres differ.
    bands = {}
    for key, heading in (("loop", "Inductive-loop traffic"), ("pmu", "PMU (Phasor"),
                         ("aqs", "EPA AQS PM2.5 monitor")):
        block = module.__doc__.split(heading, 1)[1].split("->", 1)[0]
        values = re.findall(r"(capex|O&M)\s+\$([\d,]+)–\$([\d,]+)", block)
        bands[key] = {name: tuple(int(v.replace(",", "")) for v in (low, high))
                      for name, low, high in values}
    return module.DEFAULT_UNIT_COSTS, bands


UNITS, BANDS = unit_assumptions()


def avoided(key, q):
    """Annual O&M and one-off capital in millions of USD, annualized CO2 in tonnes."""
    u = UNITS[key]
    omitted = PLANNED * (1-q)
    return (omitted*u.opex_usd_per_year/1e6, omitted*u.capex_usd/1e6,
            omitted*u.co2_kg_per_sensor/(1000*LIFETIME))


def generate():
    rows, references = [], []
    for key, name in CLASSES.items():
        u = UNITS[key]
        if rows:
            rows.append(None)
        for j, q in enumerate(RETENTION):
            om, cap, carbon = avoided(key, q)
            units = [name, f"{u.capex_usd:,.0f}", f"{u.opex_usd_per_year:,.0f}",
                     f"{u.co2_kg_per_sensor:g}"] if not j else [""]*4
            rows.append([*units, f"{q:.2f}", f"{om*1000:,.0f}", f"{cap:.2f}", f"{carbon:.2f}"])
            print(f"S8 {key} q={q:.2f}: O&M {om*1000:.0f} kUSD/yr, capital {cap:.2f} MUSD, "
                  f"CO2 {carbon:.2f} t/yr")
        references.append([name, *[f"{lo:,}--{hi:,}" for lo, hi in
                           (BANDS[key]["capex"], BANDS[key]["O&M"])]])
    body = grid(r"lrrr@{\hspace{10pt}}c@{\hspace{10pt}}rrr", ["Sensor class", r"Capex (\$)", r"O\&M (\$/yr)", r"CO$_2$ (kg)",
                "$q$", r"O\&M (\$k/yr)", r"Capex (\$M)", r"CO$_2$ (t/yr)"], rows,
                superheader=(r"& \multicolumn{3}{c}{Stylized central inputs per sensor} & & "
                             rf"\multicolumn{{3}}{{c}}{{Avoided per {PLANNED:,} planned sensors}} \\",
                             r"\cmidrule(lr){2-4}\cmidrule(lr){6-8}"))
    ranges = grid("lrr", ["Illustrative sensitivity ranges", r"Unit capex (\$)",
                           r"Annual unit O\&M (\$/yr)"], references)
    description = note(
        r"These scenarios use stylized conservative central unit assumptions with an assumed retained "
        r"fraction $q$ (not estimated experimentally). They apply only where a retained fraction $q$ meets service "
        r"tolerances, preserves mandatory anchors and spatial coverage, and satisfies reliability "
        r"requirements over repeated 30-day periods. Spectral compressibility $\rho$ alone does not "
        rf"determine $q$. Each scenario scales linearly in the avoided fraction $(1-q)$, omitting \({PLANNED:,}(1-q)\) "
        rf"installations. Capital is counted once, operation and maintenance (O\&M) annually, and assumed "
        rf"lifecycle CO$_2$ over {LIFETIME} years; no net lifecycle benefit is established. "
        r"Illustrative sensitivity ranges (including the PM$_{2.5}$ capital range of \$15,000--\$50,000, which "
        r"straddles the \$25,000 central assumption) are motivated qualitatively by highway detector operation, "
        r"EPA particulate monitoring reviews (reporting wider instrument-class ranges of \$11,000--\$85,000 "
        r"equipment and \$8,000--\$53,000/yr operating costs), and synchrophasor deployments, rather than "
        r"site-specific vendor quotes. PMU, phasor measurement unit.")
    source = "% Central unit assumptions from DEFAULT_UNIT_COSTS in sensingcompress/economics.py"
    write_table("si_table_s8_economics", [source + "\n" + body, r"\medskip" + ranges, description])
    print("S8 | DEFAULT_UNIT_COSTS, documented unit ranges", BANDS)
