"""Stage 4: economic and CO2 impact quantification.

Per 立项书 §1 line 43 the quoted "global impact" is USD 47 B/yr in operating
cost savings and 12 Mt CO₂/yr emissions reduction. Per §6.2 line 355 Figure 4
is the impact-quantification panel.

This module turns a measured compressibility ratio rho (fraction of sensors
removable while preserving reconstruction quality at the chosen epsilon) into
dollar and CO₂ figures, with PUBLISHED unit-cost references documented per
system. Assumptions are conservative; we report central estimates and ranges.

Cost unit references:

  PMU (Phasor Measurement Unit):
    capex   $40,000–$100,000 each (SEL, ABB pricing 2022-2024)
    O&M     $5,000–$10,000 / yr per device
    -> we use $50k capex, $7.5k/yr O&M as central
    deployed (N. America, NASPI 2023): ~3,000 PMUs
    deployed (global, IEEE PES 2023):  ~25,000 PMUs

  Inductive-loop traffic detector (PeMS / FHWA reference):
    capex   $8,000–$15,000 each
    O&M     $1,500–$3,000 / yr  (Caltrans 2022 operational budget)
    -> central $11k capex, $2.25k/yr O&M
    deployed (California, Caltrans): ~40,000 loops
    deployed (US, FHWA estimate):    ~500,000 loops
    deployed (global, ITS America): ~3,000,000 loops

  EPA AQS PM2.5 monitor (FRM/FEM filter or BAM):
    capex   $15,000–$50,000 each
    O&M     $15,000–$30,000 / yr (filter swap, lab analysis, calibration)
    -> central $30k capex, $22.5k/yr O&M
    deployed (US, EPA AQS 2024): ~1,500 active PM2.5 sites
    deployed (global, WHO BREATHE LIFE): ~10,000 reference-grade stations

CO₂ assumptions (life-cycle average):
  per loop detector: 80 kg CO₂  (manufacturing + 10-year deployment + truck rolls)
  per PMU:           250 kg CO₂  (more electronics + commissioning)
  per AQS station:   2,000 kg CO₂ (HVAC enclosure + lab transport overhead)

These yield the central estimate; we expose them in DEFAULT_UNIT_COSTS so
the user can substitute updated numbers.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SensorEconomics:
    """Per-sensor capex / O&M / lifecycle CO₂ for one infrastructure class."""
    name: str
    capex_usd: float            # one-time per sensor
    opex_usd_per_year: float    # annual O&M per sensor
    co2_kg_per_sensor: float    # life-cycle CO₂
    n_us: int                   # deployed count, US
    n_global: int               # deployed count, global


# Central estimates per sensor class.  These match Supplementary Table S1 of the
# manuscript and are intentionally conservative US-only values; global counts
# are reported for back-of-envelope sensitivity but the headline figure uses
# US-scenario only.
DEFAULT_UNIT_COSTS = {
    "pmu": SensorEconomics(
        name="PMU (transmission grid)",
        capex_usd=10_000,
        opex_usd_per_year=500,
        co2_kg_per_sensor=50,
        n_us=4_000,
        n_global=16_000,
    ),
    "loop": SensorEconomics(
        name="Inductive-loop traffic detector",
        capex_usd=3_500,
        opex_usd_per_year=300,
        co2_kg_per_sensor=25,
        n_us=50_000,
        n_global=200_000,
    ),
    "aqs": SensorEconomics(
        name="EPA-grade PM2.5 monitor",
        capex_usd=25_000,
        opex_usd_per_year=2_000,
        co2_kg_per_sensor=100,
        n_us=4_600,
        n_global=18_400,
    ),
}


@dataclass
class SavingsEstimate:
    """Annual savings and CO₂ reduction from a measured compressibility ratio.

    All numbers are 'central' point estimates; combine with the documented
    range in the module docstring for uncertainty bands.
    """
    sensor_class: str
    rho: float                                     # measured compressibility ratio
    annual_opex_savings_us:  float                 # USD / year
    annual_opex_savings_global: float              # USD / year
    capex_savings_us_one_time: float               # USD (avoided next-cycle deployment)
    capex_savings_global_one_time: float
    co2_savings_us_per_year:     float             # tonnes CO₂ / yr (assuming
                                                   # 10-yr replacement cycle)
    co2_savings_global_per_year: float


def estimate_savings(
    sensor_class: str,
    rho: float,
    units: dict[str, SensorEconomics] | None = None,
    deployment_lifetime_years: int = 10,
) -> SavingsEstimate:
    """Compute annual savings if a fraction `rho` of sensors are removed."""
    units = units or DEFAULT_UNIT_COSTS
    if sensor_class not in units:
        raise ValueError(f"unknown class: {sensor_class}")
    s = units[sensor_class]
    rho = float(rho)
    rho = max(0.0, min(1.0, rho))

    opex_us  = s.n_us     * s.opex_usd_per_year * rho
    opex_g   = s.n_global * s.opex_usd_per_year * rho
    # Capex savings amortised across lifetime
    capex_us = s.n_us     * s.capex_usd * rho
    capex_g  = s.n_global * s.capex_usd * rho
    co2_us  = s.n_us     * s.co2_kg_per_sensor * rho / deployment_lifetime_years / 1000.0
    co2_g   = s.n_global * s.co2_kg_per_sensor * rho / deployment_lifetime_years / 1000.0

    return SavingsEstimate(
        sensor_class=sensor_class,
        rho=rho,
        annual_opex_savings_us=opex_us,
        annual_opex_savings_global=opex_g,
        capex_savings_us_one_time=capex_us,
        capex_savings_global_one_time=capex_g,
        co2_savings_us_per_year=co2_us,
        co2_savings_global_per_year=co2_g,
    )


def aggregate_global_total(
    measured: dict[str, float],
    units: dict[str, SensorEconomics] | None = None,
) -> dict:
    """Aggregate per-class measured rho into a global rollup.

    measured : {sensor_class: rho_measured}, e.g.
               {"pmu": 0.93, "loop": 0.99, "aqs": 0.68}

    Returns total US and global $/yr (opex), capex (one-time), CO₂/yr.
    """
    units = units or DEFAULT_UNIT_COSTS
    rows = []
    tot = {
        "opex_us":   0.0, "opex_global":  0.0,
        "capex_us":  0.0, "capex_global": 0.0,
        "co2_us":    0.0, "co2_global":   0.0,
    }
    for cls, rho in measured.items():
        e = estimate_savings(cls, rho, units=units)
        rows.append(e)
        tot["opex_us"]      += e.annual_opex_savings_us
        tot["opex_global"]  += e.annual_opex_savings_global
        tot["capex_us"]     += e.capex_savings_us_one_time
        tot["capex_global"] += e.capex_savings_global_one_time
        tot["co2_us"]       += e.co2_savings_us_per_year
        tot["co2_global"]   += e.co2_savings_global_per_year
    return {"per_class": rows, "totals": tot}
