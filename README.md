# KFSH-Dashboard

## ED Performance Dashboard (Dash)

This repo runs a Dash dashboard similar to the provided “ED Performance Dashboard” layout:

- **Top strip KPIs**: visits, triage ≤ 10 min, seen ≤ 30 min, boarding ≤ 240 min, % admitted, % LWBS, 72h return
- **KPI tiles**: Door-to-Doc / Door-to-Triage / Disch Time / LOS / Boarding Time (Median + AVG)
- **Charts**: monthly medians trend, physician patient counts, reg type %, LWBS vs 72h return trend

### Run

```bash
pip install -r requirements.txt
python3 app.py
```

Open the app on `http://127.0.0.1:8051`.

### Plug in your real data

By default, the app looks for a CSV at:

- `data/ed_visits.csv`

Or you can point to any CSV via:

```bash
export ED_DATA_CSV="/absolute/path/to/your.csv"
python3 app.py
```

The KPI equations are implemented in `ed_metrics.py` based on your provided analysis code (LOS uses `DEPART_DT_TM` as the endpoint).

### Expected columns (minimum)

The dashboard works best when these columns exist:

- `MRN`
- `ARRIVE_DT_TM` (or `CHECKIN_DT_TM` / `REG_DT_TM`)
- `TRIAGE_DATE`
- `DR_EXAM_DATE`
- `ORIG_ORDER_DT_TM` (admit flag + boarding start)
- `DEPART_DT_TM` (LOS endpoint)
- `DISCH_DISPOSITION`
- `NURSE_UNIT`, `ACUITY_LEVEL`, `REG_TYPE`, `ENCOUNTER_TYPE`
- `PRIMARY_PHYSICIAN` (for the physician chart)

If some columns are missing, the dashboard will still run but may show “—” or “No data” for specific KPIs/charts.