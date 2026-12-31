# src/build_dashboard.py
# Generates a self-contained Interactive CFO Executive Dashboard (HTML)
# Zero extra dependencies beyond pandas/numpy (uses Plotly.js CDN in browser).

import os
import json
import pandas as pd


def build_dashboard():
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    outputs_dir = os.path.join(project_root, "outputs")
    sim_csv = os.path.join(outputs_dir, "simulation_results.csv")
    sum_csv = os.path.join(outputs_dir, "monthly_bill_summary.csv")

    if not os.path.exists(sim_csv) or not os.path.exists(sum_csv):
        # Fallback if script is run directly in the same folder as CSVs
        if os.path.exists("simulation_results.csv") and os.path.exists("monthly_bill_summary.csv"):
            sim_csv = "simulation_results.csv"
            sum_csv = "monthly_bill_summary.csv"
            outputs_dir = "."
        else:
            raise FileNotFoundError(
                "Could not find outputs/simulation_results.csv and outputs/monthly_bill_summary.csv. "
                "Run src/simulate_load.py and src/bess_controller.py first."
            )

    df_sim = pd.read_csv(sim_csv, parse_dates=["Timestamp"])
    df_sum = pd.read_csv(sum_csv)

    # Extract summary rows
    row_no = df_sum[df_sum["Scenario"] == "Without_BESS"].iloc[0]
    row_with = df_sum[df_sum["Scenario"] == "With_BESS"].iloc[0]

    bill_no = float(row_no["Total_Monthly_Bill_Rs"])
    bill_with = float(row_with["Total_Monthly_Bill_Rs"])
    monthly_savings = bill_no - bill_with
    annual_savings = monthly_savings * 12.0

    dem_pen_no = float(row_no["Demand_And_Penalty_Rs"])
    dem_pen_with = float(row_with["Demand_And_Penalty_Rs"])
    en_tod_no = float(row_no["Energy_Wheeling_ToD_Rs"])
    en_tod_with = float(row_with["Energy_Wheeling_ToD_Rs"])
    other_no = bill_no - dem_pen_no - en_tod_no
    other_with = bill_with - dem_pen_with - en_tod_with

    # Compute exact Year-1 demand vs energy savings split (matching Factory_BESS_CFO_Model.xlsx)
    yr1_dem_sav = (dem_pen_no - dem_pen_with) * 12.0 * (1.0 + 0.075 - 0.01)
    yr1_en_sav = annual_savings - yr1_dem_sav

    # Compact 15-minute records for fast client-side filtering (2,880 rows)
    df_sim["Hour"] = df_sim["Timestamp"].dt.hour
    df_sim["Day"] = df_sim["Timestamp"].dt.day
    df_sim["Date"] = df_sim["Timestamp"].dt.strftime("%Y-%m-%d")
    df_sim["TS_Str"] = df_sim["Timestamp"].dt.strftime("%Y-%m-%d %H:%M")

    # Breach day count (06:00-24:00)
    df_bill_hrs = df_sim[df_sim["Hour"] >= 6]
    breach_days_no = int((df_bill_hrs.groupby("Date")["Grid_Import_Without_BESS_kVA"].max() > 500.0).sum())
    breach_days_with = int((df_bill_hrs.groupby("Date")["Grid_Import_With_BESS_kVA"].max() > 500.0).sum())

    # Pack columnar arrays for tiny payload & instant browser responsiveness
    payload = {
        "meta": {
            "fy": "FY 2026-27",
            "category": "HT-I(A) Industry (11/22/33 kV)",
            "season": "Oct-Mar (-25% Solar / +25% Peak)",
            "contract_demand_kva": 500.0,
            "target_shave_kva": 440.0,
            "bess_kw": 200.0,
            "bess_kwh": 400.0,
            "default_capex_per_kwh": 22000.0,
            "breach_days_no": breach_days_no,
            "breach_days_with": breach_days_with,
        },
        "summary": {
            "bill_no": round(bill_no, 2),
            "bill_with": round(bill_with, 2),
            "monthly_savings": round(monthly_savings, 2),
            "annual_savings": round(annual_savings, 2),
            "yr1_dem_sav": round(yr1_dem_sav, 2),
            "yr1_en_sav": round(yr1_en_sav, 2),
            "md_no": float(row_no["Recorded_MD_kVA"]),
            "md_with": float(row_with["Recorded_MD_kVA"]),
            "excess_no": float(row_no["Excess_MD_kVA"]),
            "excess_with": float(row_with["Excess_MD_kVA"]),
            "bill_components": {
                "labels": ["Demand & Penalty", "Energy, Wheeling & ToD", "FAC, Taxes & GSC", "Total Monthly Bill"],
                "without_lakhs": [
                    round(dem_pen_no / 1e5, 2),
                    round(en_tod_no / 1e5, 2),
                    round(other_no / 1e5, 2),
                    round(bill_no / 1e5, 2),
                ],
                "with_lakhs": [
                    round(dem_pen_with / 1e5, 2),
                    round(en_tod_with / 1e5, 2),
                    round(other_with / 1e5, 2),
                    round(bill_with / 1e5, 2),
                ],
            },
        },
        "intervals": {
            "ts": df_sim["TS_Str"].tolist(),
            "date": df_sim["Date"].tolist(),
            "day": df_sim["Day"].tolist(),
            "hr": df_sim["Hour"].tolist(),
            "dt": df_sim["Day_Type"].tolist(),
            "tod": df_sim["ToD_Slot"].tolist(),
            "no_kva": [round(x, 2) for x in df_sim["Grid_Import_Without_BESS_kVA"].tolist()],
            "with_kva": [round(x, 2) for x in df_sim["Grid_Import_With_BESS_kVA"].tolist()],
            "bess_kw": [round(x, 2) for x in df_sim["BESS_Power_kW"].tolist()],
            "soc": [round(x, 2) for x in df_sim["Battery_SoC_Pct"].tolist()],
            "solar_kw": [round(x, 2) for x in df_sim["Solar_Gen_kW"].tolist()],
            "act": df_sim["Controller_Action"].tolist(),
        },
    }

    data_json = json.dumps(payload, separators=(",", ":"))

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Factory Peak-Demand Shaver &amp; BESS ROI Cockpit (Maharashtra MSEDCL)</title>
  <script src="https://cdn.plot.ly/plotly-2.32.0.min.js"></script>
  <style>
    :root {{
      --dark-green: #1B4332;
      --mid-green: #2D6A4F;
      --soft-sage: #D8F3DC;
      --ivory: #F8F9F5;
      --white: #FFFFFF;
      --border: #CFD8DC;
      --text-dark: #1C252C;
      --text-muted: #546E7A;
      --brick-red: #C0392B;
      --amber: #D4A373;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
      background: var(--ivory);
      color: var(--text-dark);
      line-height: 1.45;
      padding: 18px 22px 36px;
    }}
    .container {{ max-width: 1440px; margin: 0 auto; }}

    /* Header */
    .header {{
      background: linear-gradient(135deg, var(--dark-green), var(--mid-green));
      color: var(--white);
      border-radius: 12px;
      padding: 20px 24px;
      margin-bottom: 16px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 12px;
    }}
    .header h1 {{ font-size: 1.45rem; font-weight: 700; letter-spacing: -0.01em; }}
    .header p {{ font-size: 0.9rem; color: var(--soft-sage); margin-top: 4px; }}
    .badge {{
      background: rgba(255, 255, 255, 0.14);
      border: 1px solid rgba(216, 243, 220, 0.4);
      color: var(--soft-sage);
      padding: 6px 12px;
      border-radius: 20px;
      font-size: 0.8rem;
      font-weight: 600;
    }}

    /* Filter Bar */
    .controls {{
      background: var(--white);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px 18px;
      margin-bottom: 16px;
      display: flex;
      flex-wrap: wrap;
      gap: 18px;
      align-items: center;
      justify-content: space-between;
    }}
    .control-group {{ display: flex; flex-direction: column; gap: 5px; }}
    .control-label {{
      font-size: 0.72rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--text-muted);
    }}
    .btn-group {{ display: flex; gap: 6px; flex-wrap: wrap; }}
    .slicer-btn {{
      border: 1px solid var(--border);
      background: var(--ivory);
      color: var(--text-dark);
      padding: 6px 12px;
      border-radius: 6px;
      font-size: 0.82rem;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.15s ease;
    }}
    .slicer-btn:hover {{ border-color: var(--mid-green); }}
    .slicer-btn.active {{
      background: var(--dark-green);
      color: var(--white);
      border-color: var(--dark-green);
    }}
    .slider-wrap {{ display: flex; align-items: center; gap: 10px; min-width: 240px; }}
    .slider-wrap input[type="range"] {{ accent-color: var(--dark-green); width: 150px; cursor: pointer; }}
    .slider-val {{ font-weight: 700; color: var(--dark-green); font-size: 0.88rem; min-width: 95px; }}

    /* KPI Grid */
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(5, 1fr);
      gap: 14px;
      margin-bottom: 16px;
    }}
    .kpi-card {{
      background: var(--white);
      border: 1px solid var(--border);
      border-left: 5px solid var(--dark-green);
      border-radius: 10px;
      padding: 14px 16px;
    }}
    .kpi-title {{
      font-size: 0.73rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--mid-green);
    }}
    .kpi-value {{
      font-size: 1.55rem;
      font-weight: 700;
      color: var(--dark-green);
      margin: 4px 0 3px;
    }}
    .kpi-sub {{ font-size: 0.78rem; color: var(--text-muted); }}

    /* Chart Layout Rows */
    .row-hero {{
      display: grid;
      grid-template-columns: 2.15fr 1fr;
      gap: 16px;
      margin-bottom: 16px;
    }}
    .row-half {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 16px;
      margin-bottom: 16px;
    }}
    .row-bottom {{
      display: grid;
      grid-template-columns: 1.45fr 1fr;
      gap: 16px;
    }}
    .card {{
      background: var(--white);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 16px 18px;
    }}
    .card-header {{
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      margin-bottom: 8px;
      flex-wrap: wrap;
      gap: 8px;
    }}
    .card-title {{ font-size: 0.98rem; font-weight: 700; color: var(--text-dark); }}
    .card-note {{ font-size: 0.78rem; color: var(--text-muted); }}
    .chart-box {{ width: 100%; height: 340px; }}
    .chart-box-sm {{ width: 100%; height: 310px; }}

    /* Table */
    table {{ width: 100%; border-collapse: collapse; font-size: 0.84rem; margin-top: 8px; }}
    th {{
      background: var(--dark-green);
      color: var(--white);
      text-align: left;
      padding: 9px 10px;
      font-weight: 600;
    }}
    th.num, td.num {{ text-align: right; }}
    td {{ padding: 8px 10px; border-bottom: 1px solid #E5ECE9; }}
    tr:nth-child(even) td {{ background: var(--ivory); }}
    tr.total-row td {{
      background: var(--soft-sage);
      font-weight: 700;
      color: var(--dark-green);
      border-top: 2px solid var(--dark-green);
    }}
    .pill-green {{ color: #1B5E20; font-weight: 700; }}
    .pill-red {{ color: var(--brick-red); font-weight: 700; }}

    .footer {{
      margin-top: 18px;
      text-align: center;
      font-size: 0.78rem;
      color: var(--text-muted);
    }}

    @media (max-width: 1120px) {{
      .kpi-grid {{ grid-template-columns: repeat(2, 1fr); }}
      .row-hero, .row-half, .row-bottom {{ grid-template-columns: 1fr; }}
    }}
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <div>
        <h1>Maharashtra MSEDCL Factory Peak-Demand Shaver &amp; BESS ROI Cockpit</h1>
        <p>FY 2026-27 HT-I(A) Industrial (MERC Case No. 75/2025) | 500 kVA Contract Demand | 200 kW / 400 kWh LFP BESS</p>
      </div>
      <div class="badge">Live Interactive CFO Simulation | 2,880 Intervals</div>
    </div>

    <!-- Interactive Slicers & CapEx Sensitivity -->
    <div class="controls">
      <div class="control-group">
        <span class="control-label">Day Type Slicer</span>
        <div class="btn-group" id="dayTypeGroup">
          <button class="slicer-btn active" data-val="ALL">All Days (30d)</button>
          <button class="slicer-btn" data-val="Working_Day">Working Days</button>
          <button class="slicer-btn" data-val="Sunday">Sundays</button>
        </div>
      </div>

      <div class="control-group">
        <span class="control-label">ToD Tariff Slot</span>
        <div class="btn-group" id="todGroup">
          <button class="slicer-btn active" data-val="ALL">All Slots</button>
          <button class="slicer-btn" data-val="Normal_00_09">Normal (00-09)</button>
          <button class="slicer-btn" data-val="Solar_09_17">Solar (-25%)</button>
          <button class="slicer-btn" data-val="Peak_17_24">Peak (+25%)</button>
        </div>
      </div>

      <div class="control-group">
        <span class="control-label">Demand Chart View</span>
        <div class="btn-group" id="viewGroup">
          <button class="slicer-btn active" data-val="daily">Daily Peak (30d)</button>
          <button class="slicer-btn" data-val="week1">15-Min Zoom (Week 1)</button>
          <button class="slicer-btn" data-val="all15">Full 15-Min (2,880 pts)</button>
        </div>
      </div>

      <div class="control-group">
        <span class="control-label">Turnkey BESS CapEx Sensitivity (₹/kWh)</span>
        <div class="slider-wrap">
          <input type="range" id="capexSlider" min="16000" max="26000" step="1000" value="22000" />
          <span class="slider-val" id="capexLabel">₹22,000/kWh</span>
        </div>
      </div>
    </div>

    <!-- KPI Cards -->
    <div class="kpi-grid">
      <div class="kpi-card">
        <div class="kpi-title">Net Monthly Savings</div>
        <div class="kpi-value" id="kpiMonthlySav">₹2,16,294</div>
        <div class="kpi-sub" id="kpiAnnualSav">₹25.96 Lakh / year (-8.8% bill)</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-title">Peak Demand Shaved</div>
        <div class="kpi-value" id="kpiPeakShaved">143.35 kVA</div>
        <div class="kpi-sub" id="kpiPeakRange">583.35 kVA to 440.00 kVA</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-title">Excess MD Avoided</div>
        <div class="kpi-value" id="kpiExcessAvoided">83.35 kVA</div>
        <div class="kpi-sub" id="kpiBreachSub">14 breach days cut to 0</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-title">Simple Payback</div>
        <div class="kpi-value" id="kpiPayback">3.39 yrs</div>
        <div class="kpi-sub" id="kpiPaybackSub">40.7 months (@ ₹88.0L CapEx)</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-title">10-Year Project IRR</div>
        <div class="kpi-value" id="kpiIRR">28.5%</div>
        <div class="kpi-sub" id="kpiNPV">10-Yr NPV (@10%): ₹85.32L</div>
      </div>
    </div>

    <!-- Row 2: Hero Demand Chart + Dispatch Mix -->
    <div class="row-hero">
      <div class="card">
        <div class="card-header">
          <span class="card-title">Grid Peak-Demand Shaving: Without BESS vs. With BESS (kVA)</span>
          <span class="card-note">Billing Hours 06:00-24:00 | Dashed line = 500 kVA Contract Demand Limit</span>
        </div>
        <div id="demandChart" class="chart-box"></div>
      </div>
      <div class="card">
        <div class="card-header">
          <span class="card-title">BESS Dispatch Activity Breakdown</span>
          <span class="card-note">Active intervals (excluding Idle)</span>
        </div>
        <div id="actionChart" class="chart-box"></div>
      </div>
    </div>

    <!-- Row 3: Monthly Bill Breakdown + Battery SoC -->
    <div class="row-half">
      <div class="card">
        <div class="card-header">
          <span class="card-title">Monthly MSEDCL Bill Breakdown (₹ Lakhs)</span>
          <span class="card-note">Includes 7.5% ED, ToSE, 1% PPD &amp; ₹1.42/unit GSC</span>
        </div>
        <div id="billChart" class="chart-box-sm"></div>
      </div>
      <div class="card">
        <div class="card-header">
          <span class="card-title">Battery State of Charge (SoC %) &amp; 35% Spike Reserve</span>
          <span class="card-note">15% hard floor | 35% spike reserve | 90% max limit</span>
        </div>
        <div id="socChart" class="chart-box-sm"></div>
      </div>
    </div>

    <!-- Row 4: 10-Year Cash Flow + ToD Energy Table -->
    <div class="row-bottom">
      <div class="card">
        <div class="card-header">
          <span class="card-title">10-Year Cumulative Cash Flow &amp; Break-Even Curve (FY 2026-27 to FY 2035-36)</span>
          <span class="card-note">MERC escalating DC (₹650-₹750/kVA), 2% LFP fade, 1.5% O&amp;M</span>
        </div>
        <div id="cashflowChart" class="chart-box-sm"></div>
      </div>
      <div class="card">
        <div class="card-header">
          <span class="card-title">ToD Energy Shift &amp; Battery Throughput</span>
          <span class="card-note">Filtered by active slicers</span>
        </div>
        <table>
          <thead>
            <tr>
              <th>ToD Slot / Metric</th>
              <th class="num">Without BESS</th>
              <th class="num">With BESS</th>
              <th class="num">Delta</th>
            </tr>
          </thead>
          <tbody id="todTableBody"></tbody>
        </table>
      </div>
    </div>

    <div class="footer">
      Generated from Python BESS Controller (`src/bess_controller.py`) | Tariff Basis: MERC Order Case No. 75 of 2025 (25 March 2026)
    </div>
  </div>

  <script>
    const DATA = {data_json};

    let state = {{
      dayType: "ALL",
      todSlot: "ALL",
      viewMode: "daily",
      capexPerKwh: DATA.meta.default_capex_per_kwh
    }};

    function fmtINR(num) {{
      return "₹" + Math.round(num).toLocaleString("en-IN");
    }}

    function fmtLakhs(num) {{
      return "₹" + (num / 1e5).toFixed(2) + "L";
    }}

    function computeIRR(cfs) {{
      let r = 0.25;
      for (let iter = 0; iter < 80; iter++) {{
        let f = 0, df = 0;
        for (let t = 0; t < cfs.length; t++) {{
          const denom = Math.pow(1 + r, t);
          f += cfs[t] / denom;
          if (t > 0) df += (-t * cfs[t]) / Math.pow(1 + r, t + 1);
        }}
        if (Math.abs(df) < 1e-12) break;
        const nextR = r - f / df;
        if (Math.abs(nextR - r) < 1e-7) {{ r = nextR; break; }}
        r = nextR;
      }}
      return r;
    }}

    function compute10YearModel(capexPerKwh) {{
      const totalCapex = DATA.meta.bess_kwh * capexPerKwh;
      const yr1Dem = DATA.summary.yr1_dem_sav;
      const yr1En = DATA.summary.yr1_en_sav;

      const dcList = [650, 700, 730, 750];
      const ecList = [8.44, 8.23, 7.52, 7.45];
      const srList = [-0.25, -0.30, -0.30, -0.30];
      for (let i = 0; i < 6; i++) {{
        dcList.push(dcList[dcList.length - 1] * 1.03);
        ecList.push(ecList[ecList.length - 1] * 1.03);
        srList.push(srList[srList.length - 1]);
      }}

      const labels = ["Yr 0 (CapEx)", "FY26-27", "FY27-28", "FY28-29", "FY29-30", "FY30-31", "FY31-32", "FY32-33", "FY33-34", "FY34-35", "FY35-36"];
      const cfs = [-totalCapex];
      const cumCfs = [-totalCapex];
      let npv = -totalCapex;

      for (let yr = 1; yr <= 10; yr++) {{
        const dSav = yr1Dem * (dcList[yr - 1] / 650.0);
        const eSav = yr1En * (ecList[yr - 1] / 8.44) * ((0.25 - srList[yr - 1]) / 0.50) * Math.pow(0.98, yr - 1);
        const om = -totalCapex * 0.015 * Math.pow(1.03, yr - 1);
        const net = dSav + eSav + om;
        cfs.push(net);
        cumCfs.push(cumCfs[cumCfs.length - 1] + net);
        npv += net / Math.pow(1.10, yr);
      }}

      const irr = computeIRR(cfs);
      const simplePaybackYrs = totalCapex / DATA.summary.annual_savings;
      return {{ totalCapex, labels, cfs, cumCfs, npv, irr, simplePaybackYrs }};
    }}

    function getFilteredIndices() {{
      const iv = DATA.intervals;
      const idxs = [];
      for (let i = 0; i < iv.ts.length; i++) {{
        if (state.dayType !== "ALL" && iv.dt[i] !== state.dayType) continue;
        if (state.todSlot !== "ALL" && iv.tod[i] !== state.todSlot) continue;
        idxs.push(i);
      }}
      return idxs;
    }}

    function renderAll() {{
      const iv = DATA.intervals;
      const idxs = getFilteredIndices();

      // 1. Update CapEx-driven KPIs and 10-Yr Cash Flow
      const fin = compute10YearModel(state.capexPerKwh);
      const pctCut = ((DATA.summary.monthly_savings / DATA.summary.bill_no) * 100).toFixed(1);
      document.getElementById("kpiMonthlySav").textContent = fmtINR(DATA.summary.monthly_savings);
      document.getElementById("kpiAnnualSav").textContent = fmtLakhs(DATA.summary.annual_savings) + " / year (-" + pctCut + "% bill)";
      document.getElementById("kpiPayback").textContent = fin.simplePaybackYrs.toFixed(2) + " yrs";
      document.getElementById("kpiPaybackSub").textContent = (fin.simplePaybackYrs * 12).toFixed(1) + " months (@ " + fmtLakhs(fin.totalCapex) + " CapEx)";
      document.getElementById("kpiIRR").textContent = (fin.irr * 100).toFixed(1) + "%";
      document.getElementById("kpiNPV").textContent = "10-Yr NPV (@10%): " + fmtLakhs(fin.npv);

      // Filtered Peak KPIs (06:00-24:00)
      let maxNo = 0, maxWith = 0;
      const breachSetNo = new Set(), breachSetWith = new Set();
      for (const i of idxs) {{
        if (iv.hr[i] >= 6) {{
          if (iv.no_kva[i] > maxNo) maxNo = iv.no_kva[i];
          if (iv.with_kva[i] > maxWith) maxWith = iv.with_kva[i];
          if (iv.no_kva[i] > 500) breachSetNo.add(iv.date[i]);
          if (iv.with_kva[i] > 500) breachSetWith.add(iv.date[i]);
        }}
      }}
      const peakShaved = Math.max(0, maxNo - maxWith);
      const excessAvoided = Math.max(0, maxNo - 500) - Math.max(0, maxWith - 500);
      document.getElementById("kpiPeakShaved").textContent = peakShaved.toFixed(2) + " kVA";
      document.getElementById("kpiPeakRange").textContent = maxNo.toFixed(1) + " kVA down to " + maxWith.toFixed(1) + " kVA";
      document.getElementById("kpiExcessAvoided").textContent = excessAvoided.toFixed(2) + " kVA";
      document.getElementById("kpiBreachSub").textContent = breachSetNo.size + " breach days cut to " + breachSetWith.size;

      // 2. Hero Demand Chart
      let xVals = [], yNo = [], yWith = [], xTitle = "";
      if (state.viewMode === "daily") {{
        const dayMap = new Map();
        for (const i of idxs) {{
          const d = iv.date[i];
          const isBillHr = iv.hr[i] >= 6;
          if (!dayMap.has(d)) dayMap.set(d, {{ no: 0, wi: 0 }});
          const obj = dayMap.get(d);
          if (isBillHr || state.todSlot === "Normal_00_09") {{
            if (iv.no_kva[i] > obj.no) obj.no = iv.no_kva[i];
            if (iv.with_kva[i] > obj.wi) obj.wi = iv.with_kva[i];
          }}
        }}
        for (const [d, obj] of dayMap.entries()) {{
          xVals.push(d);
          yNo.push(obj.no);
          yWith.push(obj.wi);
        }}
        xTitle = "Date (Oct 2026)";
      }} else {{
        const sliceIdxs = state.viewMode === "week1" ? idxs.filter(i => iv.day[i] <= 7) : idxs;
        for (const i of sliceIdxs) {{
          xVals.push(iv.ts[i]);
          yNo.push(iv.no_kva[i]);
          yWith.push(iv.with_kva[i]);
        }}
        xTitle = state.viewMode === "week1" ? "15-Min Timestamp (Oct 1-7, 2026)" : "15-Min Timestamp (Full 30 Days)";
      }}

      Plotly.newPlot("demandChart", [
        {{
          x: xVals, y: yNo, name: "Without BESS (kVA)", type: "scatter", mode: "lines",
          line: {{ color: "#C0392B", width: state.viewMode === "daily" ? 2.4 : 1.5 }}
        }},
        {{
          x: xVals, y: yWith, name: "With BESS (kVA)", type: "scatter", mode: "lines",
          line: {{ color: "#1B4332", width: state.viewMode === "daily" ? 2.8 : 1.8 }}
        }}
      ], {{
        margin: {{ l: 52, r: 18, t: 12, b: 48 }},
        paper_bgcolor: "#FFFFFF", plot_bgcolor: "#FFFFFF",
        xaxis: {{ title: xTitle, gridcolor: "#ECEFF1" }},
        yaxis: {{ title: "Grid Demand (kVA)", range: [0, 630], gridcolor: "#ECEFF1" }},
        legend: {{ orientation: "h", y: -0.22, x: 0.25 }},
        shapes: [
          {{
            type: "line", xref: "paper", x0: 0, x1: 1, y0: 500, y1: 500,
            line: {{ color: "#455A64", width: 2, dash: "dash" }}
          }},
          {{
            type: "line", xref: "paper", x0: 0, x1: 1, y0: 440, y1: 440,
            line: {{ color: "#52B788", width: 1.5, dash: "dot" }}
          }}
        ],
        annotations: [
          {{
            xref: "paper", x: 0.99, y: 515, text: "500 kVA Contract Demand Limit",
            showarrow: false, xanchor: "right", font: {{ size: 11, color: "#455A64" }}
          }}
        ]
      }}, {{ responsive: true, displayModeBar: true }});

      // 3. Controller Action Breakdown Donut
      const actCounts = {{}};
      for (const i of idxs) {{
        const a = iv.act[i];
        if (a === "Idle") continue;
        actCounts[a] = (actCounts[a] || 0) + 1;
      }}
      const actLabels = Object.keys(actCounts);
      const actValues = Object.values(actCounts);
      const actColors = {{
        "Peak_Shaving_Discharge": "#C0392B",
        "Evening_Peak_Discharge": "#1B4332",
        "Solar_ToD_Grid_Charge": "#2D6A4F",
        "Stranded_Solar_Charge": "#D4A373"
      }};

      Plotly.newPlot("actionChart", [{{
        type: "pie",
        hole: 0.52,
        labels: actLabels.map(s => s.replaceAll("_", " ")),
        values: actValues,
        marker: {{ colors: actLabels.map(s => actColors[s] || "#74C69D") }},
        textinfo: "percent",
        hovertemplate: "<b>%{{label}}</b><br>Intervals: %{{value}} (%{{percent}})<extra></extra>"
      }}], {{
        margin: {{ l: 10, r: 10, t: 10, b: 56 }},
        paper_bgcolor: "#FFFFFF",
        legend: {{ orientation: "h", y: -0.18, font: {{ size: 11 }} }}
      }}, {{ responsive: true, displayModeBar: false }});

      // 4. Monthly Bill Breakdown Bar Chart
      const bc = DATA.summary.bill_components;
      Plotly.newPlot("billChart", [
        {{
          x: bc.labels, y: bc.without_lakhs, name: "Without BESS (₹L)", type: "bar",
          marker: {{ color: "#C0392B" }}, text: bc.without_lakhs.map(v => "₹" + v.toFixed(2) + "L"), textposition: "outside"
        }},
        {{
          x: bc.labels, y: bc.with_lakhs, name: "With BESS (₹L)", type: "bar",
          marker: {{ color: "#2D6A4F" }}, text: bc.with_lakhs.map(v => "₹" + v.toFixed(2) + "L"), textposition: "outside"
        }}
      ], {{
        barmode: "group",
        margin: {{ l: 48, r: 14, t: 18, b: 48 }},
        paper_bgcolor: "#FFFFFF", plot_bgcolor: "#FFFFFF",
        yaxis: {{ title: "Monthly Cost (₹ Lakhs)", range: [0, 29], gridcolor: "#ECEFF1" }},
        legend: {{ orientation: "h", y: -0.22, x: 0.25 }}
      }}, {{ responsive: true, displayModeBar: false }});

      // 5. Battery SoC Chart
      const socSlice = state.viewMode === "all15" ? idxs : idxs.filter(i => iv.day[i] <= 7);
      const socX = socSlice.map(i => iv.ts[i]);
      const socY = socSlice.map(i => iv.soc[i]);
      Plotly.newPlot("socChart", [{{
        x: socX, y: socY, name: "Battery SoC (%)", type: "scatter", mode: "lines",
        fill: "tozeroy", fillcolor: "rgba(45, 106, 79, 0.16)",
        line: {{ color: "#2D6A4F", width: 2 }}
      }}], {{
        margin: {{ l: 48, r: 16, t: 14, b: 44 }},
        paper_bgcolor: "#FFFFFF", plot_bgcolor: "#FFFFFF",
        xaxis: {{ title: state.viewMode === "all15" ? "Full 30 Days" : "Week 1 (Oct 1-7, 2026)", gridcolor: "#ECEFF1" }},
        yaxis: {{ title: "State of Charge (%)", range: [0, 100], gridcolor: "#ECEFF1" }},
        shapes: [
          {{ type: "line", xref: "paper", x0: 0, x1: 1, y0: 35, y1: 35, line: {{ color: "#D4A373", width: 2, dash: "dash" }} }},
          {{ type: "line", xref: "paper", x0: 0, x1: 1, y0: 15, y1: 15, line: {{ color: "#C0392B", width: 1.5, dash: "dot" }} }}
        ],
        annotations: [
          {{ xref: "paper", x: 0.99, y: 40, text: "35% Spike Reserve Floor", showarrow: false, xanchor: "right", font: {{ size: 10.5, color: "#9C6644" }} }}
        ]
      }}, {{ responsive: true, displayModeBar: false }});

      // 6. 10-Year Cumulative Cash Flow Chart
      const cfLakhs = fin.cumCfs.map(v => +(v / 1e5).toFixed(2));
      Plotly.newPlot("cashflowChart", [{{
        x: fin.labels, y: cfLakhs, name: "Cumulative Cash Flow (₹ Lakhs)", type: "scatter", mode: "lines+markers",
        line: {{ color: "#1B4332", width: 3 }},
        marker: {{ size: 7, color: cfLakhs.map(v => v >= 0 ? "#1B5E20" : "#C0392B") }},
        fill: "tozeroy", fillcolor: "rgba(27, 67, 50, 0.10)",
        hovertemplate: "<b>%{{x}}</b><br>Cumulative CF: ₹%{{y:.2f}} Lakh<extra></extra>"
      }}], {{
        margin: {{ l: 55, r: 16, t: 16, b: 48 }},
        paper_bgcolor: "#FFFFFF", plot_bgcolor: "#FFFFFF",
        yaxis: {{ title: "Cumulative Cash Flow (₹ Lakhs)", gridcolor: "#ECEFF1", zeroline: true, zerolinecolor: "#455A64", zerolinewidth: 2 }},
        xaxis: {{ gridcolor: "#ECEFF1" }}
      }}, {{ responsive: true, displayModeBar: false }});

      // 7. ToD Energy Shift Table
      const slotAgg = {{
        "Normal_00_09": {{ label: "Normal Hours (00-09, 0%)", no: 0, wi: 0 }},
        "Solar_09_17": {{ label: "Solar Hours (09-17, -25%)", no: 0, wi: 0 }},
        "Peak_17_24": {{ label: "Evening Peak (17-24, +25%)", no: 0, wi: 0 }}
      }};
      let chgKwh = 0, dischKwh = 0, solarKwh = 0;
      for (const i of idxs) {{
        const s = iv.tod[i];
        slotAgg[s].no += iv.no_kva[i] * 0.25;
        slotAgg[s].wi += iv.with_kva[i] * 0.25;
        if (iv.bess_kw[i] > 0) dischKwh += iv.bess_kw[i] * 0.25;
        if (iv.bess_kw[i] < 0) chgKwh += -iv.bess_kw[i] * 0.25;
        solarKwh += iv.solar_kw[i] * 0.25;
      }}
      let totNo = 0, totWi = 0;
      let htmlRows = "";
      for (const key of ["Normal_00_09", "Solar_09_17", "Peak_17_24"]) {{
        const r = slotAgg[key];
        totNo += r.no; totWi += r.wi;
        const delta = r.wi - r.no;
        const cls = (key === "Peak_17_24" && delta < 0) ? "pill-green" : "";
        htmlRows += `<tr>
          <td>${{r.label}}</td>
          <td class="num">${{Math.round(r.no).toLocaleString("en-IN")}} kVAh</td>
          <td class="num">${{Math.round(r.wi).toLocaleString("en-IN")}} kVAh</td>
          <td class="num ${{cls}}">${{delta >= 0 ? "+" : ""}}${{Math.round(delta).toLocaleString("en-IN")}}</td>
        </tr>`;
      }}
      const totDelta = totWi - totNo;
      htmlRows += `<tr class="total-row">
        <td>Total Billed Grid Energy</td>
        <td class="num">${{Math.round(totNo).toLocaleString("en-IN")}} kVAh</td>
        <td class="num">${{Math.round(totWi).toLocaleString("en-IN")}} kVAh</td>
        <td class="num">${{totDelta >= 0 ? "+" : ""}}${{Math.round(totDelta).toLocaleString("en-IN")}}</td>
      </tr>`;
      htmlRows += `<tr>
        <td>BESS Charged / Discharged</td>
        <td class="num">0 kWh</td>
        <td class="num">${{Math.round(chgKwh).toLocaleString("en-IN")}} / ${{Math.round(dischKwh).toLocaleString("en-IN")}} kWh</td>
        <td class="num pill-green">${{chgKwh > 0 ? ((dischKwh / chgKwh) * 100).toFixed(1) + "% RTE" : "-"}}</td>
      </tr>`;
      htmlRows += `<tr>
        <td>Rooftop Solar Generated (180 kWp)</td>
        <td class="num">${{Math.round(solarKwh).toLocaleString("en-IN")}} kWh</td>
        <td class="num">${{Math.round(solarKwh).toLocaleString("en-IN")}} kWh</td>
        <td class="num">₹1.42/u GSC</td>
      </tr>`;
      document.getElementById("todTableBody").innerHTML = htmlRows;
    }}

    // Wire up slicers
    function bindGroup(groupId, stateKey) {{
      const el = document.getElementById(groupId);
      el.querySelectorAll(".slicer-btn").forEach(btn => {{
        btn.addEventListener("click", () => {{
          el.querySelectorAll(".slicer-btn").forEach(b => b.classList.remove("active"));
          btn.classList.add("active");
          state[stateKey] = btn.dataset.val;
          renderAll();
        }});
      }});
    }}
    bindGroup("dayTypeGroup", "dayType");
    bindGroup("todGroup", "todSlot");
    bindGroup("viewGroup", "viewMode");

    const slider = document.getElementById("capexSlider");
    slider.addEventListener("input", () => {{
      state.capexPerKwh = Number(slider.value);
      document.getElementById("capexLabel").textContent = "₹" + state.capexPerKwh.toLocaleString("en-IN") + "/kWh";
      renderAll();
    }});

    renderAll();
  </script>
</body>
</html>
"""

    out_html = os.path.join(outputs_dir, "Factory_BESS_Executive_Dashboard.html")
    with open(out_html, "w", encoding="utf-8") as f:
        f.write(html_content)
    print(f"[OK] Built interactive CFO dashboard -> {out_html} ({os.path.getsize(out_html):,} bytes)")


if __name__ == "__main__":
    build_dashboard()
