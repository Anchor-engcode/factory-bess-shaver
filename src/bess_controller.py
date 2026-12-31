# src/bess_controller.py
import os
import numpy as np
import pandas as pd
from config import TARIFF_CONFIG, BESS_CONFIG


def run_bess_dispatch(df: pd.DataFrame) -> pd.DataFrame:
    dt_hours = 0.25  # 15-minute interval
    pf = TARIFF_CONFIG["power_factor"]

    cap_kwh = BESS_CONFIG["energy_capacity_kwh"]
    max_p_kw = BESS_CONFIG["power_rating_kw"]
    target_kva = BESS_CONFIG["target_shave_kva"]
    target_kw = target_kva * pf

    rte = BESS_CONFIG["round_trip_efficiency"]
    eta_c = np.sqrt(rte)
    eta_d = np.sqrt(rte)

    soc_min_kwh = cap_kwh * BESS_CONFIG["soc_min_pct"]
    soc_spike_reserve_kwh = cap_kwh * BESS_CONFIG["soc_spike_reserve_pct"]
    soc_max_kwh = cap_kwh * BESS_CONFIG["soc_max_pct"]
    soc_kwh = cap_kwh * BESS_CONFIG["initial_soc_pct"]

    bess_power_list = []       # Positive = Discharge, Negative = Charge
    soc_pct_list = []
    grid_imp_with_kw = []
    grid_imp_with_kva = []
    solar_exp_with_kw = []
    action_list = []

    for row in df.itertuples():
        hour = row.Timestamp.hour
        tod = row.ToD_Slot
        load_kw = row.Factory_Load_kW
        solar_kw = row.Solar_Gen_kW
        net_kw = load_kw - solar_kw  # Positive = factory needs grid power; Negative = surplus solar

        bess_kw = 0.0
        action = "Idle"

        # Priority 1: Peak-Demand Shaving during Billing Hours (06:00 to 24:00)
        # Allowed to draw down to hard soc_min_kwh (15%) to guarantee zero MD breaches
        if hour >= 6 and net_kw > target_kw and soc_kwh > soc_min_kwh:
            needed_kw = net_kw - target_kw
            max_avail_kw = (soc_kwh - soc_min_kwh) * eta_d / dt_hours
            bess_kw = min(max_p_kw, needed_kw, max_avail_kw)
            action = "Peak_Shaving_Discharge"

        # Priority 2: Capture Stranded Rooftop Solar during Solar Hours (09:00 to 17:00)
        elif tod == "Solar_09_17" and net_kw < 0 and soc_kwh < soc_max_kwh:
            surplus_solar_kw = -net_kw
            max_room_kw = (soc_max_kwh - soc_kwh) / (eta_c * dt_hours)
            charge_kw = min(max_p_kw, surplus_solar_kw, max_room_kw)
            bess_kw = -charge_kw
            action = "Stranded_Solar_Charge"

        # Priority 3: Discounted Solar-Hour Grid Charging (09:00 to 17:00) without breaching target_kw
        elif tod == "Solar_09_17" and 0 <= net_kw < target_kw and soc_kwh < soc_max_kwh:
            grid_headroom_kw = target_kw - net_kw
            max_room_kw = (soc_max_kwh - soc_kwh) / (eta_c * dt_hours)
            charge_kw = min(max_p_kw, grid_headroom_kw, max_room_kw)
            bess_kw = -charge_kw
            action = "Solar_ToD_Grid_Charge"

        # Priority 4: Evening Peak Arbitrage Discharge (17:00 to 24:00, +25% surcharge)
        # Stops at soc_spike_reserve_kwh (35%) so emergency reserve remains for late/morning spikes
        elif tod == "Peak_17_24" and net_kw > 0 and soc_kwh > soc_spike_reserve_kwh:
            max_avail_kw = (soc_kwh - soc_spike_reserve_kwh) * eta_d / dt_hours
            bess_kw = min(max_p_kw, 40.0, net_kw, max_avail_kw)
            action = "Evening_Peak_Discharge"

        # Update Battery State of Charge (kWh)
        if bess_kw > 0:
            soc_kwh -= (bess_kw * dt_hours) / eta_d
        elif bess_kw < 0:
            soc_kwh += (-bess_kw * dt_hours) * eta_c

        soc_kwh = float(np.clip(soc_kwh, soc_min_kwh, soc_max_kwh))

        # Final Grid Exchange With BESS
        final_net_kw = net_kw - bess_kw
        final_imp_kw = round(max(0.0, final_net_kw), 2)
        final_exp_kw = round(max(0.0, -final_net_kw), 2)
        final_imp_kva = round(final_imp_kw / pf, 2)

        bess_power_list.append(round(bess_kw, 2))
        soc_pct_list.append(round((soc_kwh / cap_kwh) * 100.0, 2))
        grid_imp_with_kw.append(final_imp_kw)
        grid_imp_with_kva.append(final_imp_kva)
        solar_exp_with_kw.append(final_exp_kw)
        action_list.append(action)

    out = df.copy()
    out["BESS_Power_kW"] = bess_power_list
    out["Battery_SoC_Pct"] = soc_pct_list
    out["Grid_Import_With_BESS_kW"] = grid_imp_with_kw
    out["Grid_Import_With_BESS_kVA"] = grid_imp_with_kva
    out["Solar_Export_With_BESS_kW"] = solar_exp_with_kw
    out["Controller_Action"] = action_list
    return out


def calculate_msedcl_bill(df: pd.DataFrame, imp_kva_col: str) -> dict:
    dt = 0.25
    pf = TARIFF_CONFIG["power_factor"]
    cd = TARIFF_CONFIG["contract_demand_kva"]
    dc_rate = TARIFF_CONFIG["demand_charge_per_kva"]
    ec_rate = TARIFF_CONFIG["base_energy_charge"]
    wc_rate = TARIFF_CONFIG["wheeling_charge"]
    fac_rate = TARIFF_CONFIG["fac_per_kvah"]
    tod_mult = TARIFF_CONFIG["tod_multipliers"]

    # 1. Billing Demand (3-test rule; Zone A 00:00-06:00 excluded from MD)
    billing_hours_df = df[df["Timestamp"].dt.hour >= 6]
    recorded_md_kva = billing_hours_df[imp_kva_col].max()
    cd_floor_kva = cd * TARIFF_CONFIG["cd_floor_pct"]
    ratchet_11m_kva = min(cd, 0.75 * TARIFF_CONFIG["prev_11m_max_bd_kva"])
    billed_demand_kva = max(recorded_md_kva, cd_floor_kva, ratchet_11m_kva)

    normal_demand_rs = billed_demand_kva * dc_rate
    excess_kva = max(0.0, recorded_md_kva - cd)
    excess_penalty_rs = excess_kva * dc_rate * TARIFF_CONFIG["excess_demand_penalty_mult"]

    # 2. Apparent Energy (kVAh) by ToD Slot
    kvah_series = df[imp_kva_col] * dt
    total_kvah = kvah_series.sum()
    solar_kvah = kvah_series[df["ToD_Slot"] == "Solar_09_17"].sum()
    peak_kvah = kvah_series[df["ToD_Slot"] == "Peak_17_24"].sum()

    energy_charge_rs = total_kvah * ec_rate
    wheeling_charge_rs = total_kvah * wc_rate
    fac_charge_rs = total_kvah * fac_rate
    tod_net_rs = (solar_kvah * ec_rate * tod_mult["solar_09_17"]) + (
        peak_kvah * ec_rate * tod_mult["peak_17_24"]
    )

    # 3. Gross Solar Generation GSC (same in both scenarios for net-metered plants)
    gross_solar_units = (df["Solar_Gen_kW"] * dt).sum()
    gsc_rs = gross_solar_units * TARIFF_CONFIG["gsc_per_solar_unit"]

    # 4. Taxes and Prompt Payment Discount
    ed_base = (
        normal_demand_rs
        + excess_penalty_rs
        + energy_charge_rs
        + wheeling_charge_rs
        + tod_net_rs
        + fac_charge_rs
    )
    ed_rs = ed_base * TARIFF_CONFIG["electricity_duty_pct"]
    tose_rs = (total_kvah * pf) * TARIFF_CONFIG["tose_per_kwh"]
    ppd_rs = -ed_base * TARIFF_CONFIG["prompt_payment_disc_pct"]

    total_bill_rs = ed_base + ed_rs + tose_rs + ppd_rs + gsc_rs

    return {
        "Recorded_MD_kVA": round(recorded_md_kva, 2),
        "Billed_Demand_kVA": round(billed_demand_kva, 2),
        "Excess_MD_kVA": round(excess_kva, 2),
        "Total_Billed_kVAh": round(total_kvah, 1),
        "Demand_And_Penalty_Rs": round(normal_demand_rs + excess_penalty_rs, 2),
        "Energy_Wheeling_ToD_Rs": round(energy_charge_rs + wheeling_charge_rs + tod_net_rs, 2),
        "Electricity_Duty_Rs": round(ed_rs, 2),
        "GSC_Rs": round(gsc_rs, 2),
        "Total_Monthly_Bill_Rs": round(total_bill_rs, 2),
    }


if __name__ == "__main__":
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    input_path = os.path.join(project_root, "data", "factory_load_30d.csv")
    outputs_dir = os.path.join(project_root, "outputs")
    os.makedirs(outputs_dir, exist_ok=True)

    df_load = pd.read_csv(input_path, parse_dates=["Timestamp"])
    df_sim = run_bess_dispatch(df_load)

    out_csv = os.path.join(outputs_dir, "simulation_results.csv")
    df_sim.to_csv(out_csv, index=False)

    bill_without = calculate_msedcl_bill(df_sim, "Grid_Import_Without_BESS_kVA")
    bill_with = calculate_msedcl_bill(df_sim, "Grid_Import_With_BESS_kVA")

    summary_df = pd.DataFrame([
        {"Scenario": "Without_BESS", **bill_without},
        {"Scenario": "With_BESS", **bill_with},
    ])
    summary_csv = os.path.join(outputs_dir, "monthly_bill_summary.csv")
    summary_df.to_csv(summary_csv, index=False)

    monthly_savings = bill_without["Total_Monthly_Bill_Rs"] - bill_with["Total_Monthly_Bill_Rs"]
    annual_savings = monthly_savings * 12
    total_capex = BESS_CONFIG["energy_capacity_kwh"] * BESS_CONFIG["capex_per_kwh_inr"]
    payback_years = total_capex / annual_savings if annual_savings > 0 else 999

    print(f"[OK] Saved 2,880-row simulation results -> {out_csv}")
    print(f"[OK] Saved monthly bill summary        -> {summary_csv}\n")
    print(f"=== MSEDCL {TARIFF_CONFIG['active_fy']} ({TARIFF_CONFIG['season']}) MONTHLY BILL COMPARISON ===")
    print(f"Peak Demand (Without -> With): {bill_without['Recorded_MD_kVA']} kVA -> {bill_with['Recorded_MD_kVA']} kVA")
    print(f"Excess MD Penalty Avoided    : {bill_without['Excess_MD_kVA']} kVA -> {bill_with['Excess_MD_kVA']} kVA")
    print(f"Monthly Bill Without BESS    : Rs. {bill_without['Total_Monthly_Bill_Rs']:,.2f}")
    print(f"Monthly Bill With BESS       : Rs. {bill_with['Total_Monthly_Bill_Rs']:,.2f}")
    print(f"Net Monthly Savings          : Rs. {monthly_savings:,.2f}")
    print(f"Estimated Annual Savings     : Rs. {annual_savings:,.2f}")
    print(f"Simple Payback (@ Rs. 88L)   : {payback_years:.2f} years ({payback_years * 12:.1f} months)")
