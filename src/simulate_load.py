# src/simulate_load.py
import os
import numpy as np
import pandas as pd
from config import TARIFF_CONFIG


def get_tod_slot(hour: int) -> str:
    if 9 <= hour < 17:
        return "Solar_09_17"
    elif 17 <= hour < 24:
        return "Peak_17_24"
    else:
        return "Normal_00_09"


def generate_factory_data(days: int = 30, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    timestamps = pd.date_range(start="2026-10-01 00:00:00", periods=days * 96, freq="15min")

    records = []
    pf = TARIFF_CONFIG["power_factor"]

    for ts in timestamps:
        hour = ts.hour
        is_sunday = ts.dayofweek == 6
        day_type = "Sunday" if is_sunday else "Working_Day"
        tod_slot = get_tod_slot(hour)

        # 1. Factory Base Load (kW)
        if is_sunday:
            base_load = rng.normal(65.0, 8.0)
        else:
            if 0 <= hour < 6:
                base_load = rng.normal(140.0, 12.0)
            elif 6 <= hour < 9:
                base_load = rng.normal(290.0, 20.0)
            elif 9 <= hour < 18:
                base_load = rng.normal(415.0, 22.0)
            else:  # 18:00 to 24:00 evening shift
                base_load = rng.normal(385.0, 25.0)

        # Inject realistic 15-minute machine/chiller startup spikes on working days (08:00 - 22:00)
        spike_kw = 0.0
        if not is_sunday and (8 <= hour <= 22):
            if rng.random() < 0.06:
                spike_kw = rng.uniform(115.0, 165.0)

        factory_load_kw = max(40.0, round(base_load + spike_kw, 2))

        # 2. Rooftop Solar Generation (180 kWp plant, active 06:30 to 18:00)
        decimal_hour = hour + ts.minute / 60.0
        if 6.5 <= decimal_hour <= 18.0:
            solar_curve = np.sin(np.pi * (decimal_hour - 6.5) / 11.5)
            cloud_factor = rng.uniform(0.82, 1.05)
            solar_kw = round(max(0.0, 180.0 * (solar_curve ** 1.2) * cloud_factor), 2)
        else:
            solar_kw = 0.0

        # Net grid import and solar export without BESS
        net_kw = factory_load_kw - solar_kw
        grid_import_kw = round(max(0.0, net_kw), 2)
        solar_export_kw = round(max(0.0, -net_kw), 2)
        grid_import_kva = round(grid_import_kw / pf, 2)

        records.append({
            "Timestamp": ts,
            "Day_Type": day_type,
            "ToD_Slot": tod_slot,
            "Factory_Load_kW": factory_load_kw,
            "Solar_Gen_kW": solar_kw,
            "Grid_Import_Without_BESS_kW": grid_import_kw,
            "Grid_Import_Without_BESS_kVA": grid_import_kva,
            "Solar_Export_Without_BESS_kW": solar_export_kw,
        })

    return pd.DataFrame(records)


if __name__ == "__main__":
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    data_dir = os.path.join(project_root, "data")
    os.makedirs(data_dir, exist_ok=True)

    df = generate_factory_data(days=30)
    output_path = os.path.join(data_dir, "factory_load_30d.csv")
    df.to_csv(output_path, index=False)

    peak_md_kva = df[df["Timestamp"].dt.hour >= 6]["Grid_Import_Without_BESS_kVA"].max()
    print(f"[OK] Generated {len(df)} intervals (30 days) -> {output_path}")
    print(f"Peak Recorded Demand Without BESS (06:00-24:00): {peak_md_kva:.2f} kVA")
