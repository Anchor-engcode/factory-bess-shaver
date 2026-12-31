# src/config.py
# Official MSEDCL FY 2026-27 Industrial Tariff (MERC Order Case No. 75 of 2025, dated 25 March 2026)

ACTIVE_FY = "FY 2026-27"
ACTIVE_CATEGORY = "HT_I_A_HT"  # Options: "HT_I_A_HT", "HT_I_A_EHV", "LT_V_II"
SEASON = "Oct-Mar"             # Options: "Apr-Sep" (-15% solar rebate) or "Oct-Mar" (-25% solar rebate)

# Multi-year approved MSEDCL schedules (5th Control Period)
TARIFF_SCHEDULES = {
    "HT_I_A_HT": {  # 11 / 22 / 33 kV Industrial (kVAh billed)
        "FY 2025-26": {"dc_kva": 600.0, "ec_kvah": 8.68, "wc_kvah": 0.74, "gsc_unit": 1.40},
        "FY 2026-27": {"dc_kva": 650.0, "ec_kvah": 8.44, "wc_kvah": 0.81, "gsc_unit": 1.42},
        "FY 2027-28": {"dc_kva": 700.0, "ec_kvah": 8.23, "wc_kvah": 0.82, "gsc_unit": 1.38},
        "FY 2028-29": {"dc_kva": 730.0, "ec_kvah": 7.52, "wc_kvah": 0.81, "gsc_unit": 1.55},
        "FY 2029-30": {"dc_kva": 750.0, "ec_kvah": 7.45, "wc_kvah": 0.80, "gsc_unit": 1.77},
    },
    "HT_I_A_EHV": {  # 66 kV and Above Industrial (nil wheeling)
        "FY 2025-26": {"dc_kva": 600.0, "ec_kvah": 8.68, "wc_kvah": 0.00, "gsc_unit": 1.40},
        "FY 2026-27": {"dc_kva": 650.0, "ec_kvah": 8.44, "wc_kvah": 0.00, "gsc_unit": 1.42},
        "FY 2027-28": {"dc_kva": 700.0, "ec_kvah": 8.23, "wc_kvah": 0.00, "gsc_unit": 1.38},
        "FY 2028-29": {"dc_kva": 730.0, "ec_kvah": 7.52, "wc_kvah": 0.00, "gsc_unit": 1.55},
        "FY 2029-30": {"dc_kva": 750.0, "ec_kvah": 7.45, "wc_kvah": 0.00, "gsc_unit": 1.77},
    },
    "LT_V_II": {  # LT Industry >20 kW (kVAh billed)
        "FY 2025-26": {"dc_kva": 400.0, "ec_kvah": 7.76, "wc_kvah": 1.39, "gsc_unit": 1.88},
        "FY 2026-27": {"dc_kva": 420.0, "ec_kvah": 7.66, "wc_kvah": 1.52, "gsc_unit": 1.96},
        "FY 2027-28": {"dc_kva": 440.0, "ec_kvah": 7.50, "wc_kvah": 1.55, "gsc_unit": 1.93},
        "FY 2028-29": {"dc_kva": 460.0, "ec_kvah": 7.48, "wc_kvah": 1.54, "gsc_unit": 2.10},
        "FY 2029-30": {"dc_kva": 480.0, "ec_kvah": 7.51, "wc_kvah": 1.51, "gsc_unit": 2.32},
    },
}

_active_rates = TARIFF_SCHEDULES[ACTIVE_CATEGORY][ACTIVE_FY]
_solar_rebate_map = {
    "FY 2025-26": {"Apr-Sep": -0.15, "Oct-Mar": -0.25},
    "FY 2026-27": {"Apr-Sep": -0.15, "Oct-Mar": -0.25},
    "FY 2027-28": {"Apr-Sep": -0.20, "Oct-Mar": -0.30},
    "FY 2028-29": {"Apr-Sep": -0.20, "Oct-Mar": -0.30},
    "FY 2029-30": {"Apr-Sep": -0.20, "Oct-Mar": -0.30},
}

TARIFF_CONFIG = {
    "category": ACTIVE_CATEGORY,
    "active_fy": ACTIVE_FY,
    "season": SEASON,
    "contract_demand_kva": 500.0,
    "prev_11m_max_bd_kva": 480.0,       # 75% ratchet = 360 kVA (below 375 kVA CD floor)
    "cd_floor_pct": 0.75,               # 75% Contract Demand minimum billing floor (375 kVA)
    "demand_charge_per_kva": _active_rates["dc_kva"],
    "excess_demand_penalty_mult": 1.50, # +150% penalty on top of normal DC (250% marginal cost)
    "base_energy_charge": _active_rates["ec_kvah"],
    "wheeling_charge": _active_rates["wc_kvah"],
    "fac_per_kvah": 0.35,               # Representative 2026 Fuel Adjustment Charge
    "electricity_duty_pct": 0.075,      # 7.5% Maharashtra Industrial Electricity Duty
    "tose_per_kwh": 0.279,              # Tax on Sale of Electricity (27.90 paise/kWh)
    "prompt_payment_disc_pct": 0.01,    # 1.0% Prompt Payment Discount
    "gsc_per_solar_unit": _active_rates["gsc_unit"],
    "power_factor": 0.98,               # Converts kW <-> kVA and kVAh <-> kWh
    "tod_multipliers": {
        "normal_00_09": 0.00,           # 00:00-09:00 -> 0% (Night rebate abolished)
        "solar_09_17": _solar_rebate_map[ACTIVE_FY][SEASON],
        "peak_17_24": 0.25,             # 17:00-24:00 -> +25% for HT/LT Industrial
    },
}

BESS_CONFIG = {
    "power_rating_kw": 200.0,           # Max charge/discharge power
    "energy_capacity_kwh": 400.0,       # 2-hour LFP battery container
    "target_shave_kva": 440.0,          # Safely below 500 kVA CD and above 375 kVA floor
    "round_trip_efficiency": 0.88,      # 88% AC-to-AC round-trip efficiency
    "soc_min_pct": 0.15,                # 15% hard min reserve (60 kWh)
    "soc_spike_reserve_pct": 0.35,      # Keep 15%-35% SoC strictly reserved for Peak-Shaving spikes
    "soc_max_pct": 0.90,                # 90% max limit (360 kWh)
    "initial_soc_pct": 0.50,            # Start simulation at 50% (200 kWh)
    "capex_per_kwh_inr": 22000.0,       # Rs. 22,000/kWh (Rs. 88 Lakh total)
}
