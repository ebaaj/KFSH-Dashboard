from __future__ import annotations

import math
from typing import Any

import dash
from dash import dcc, html
from dash.dependencies import Input, Output
import plotly.express as px
import plotly.graph_objects as go
import pandas as pd

from ed_metrics import EdConfig, load_ed_data, prepare_ed_df


CFG = EdConfig()
RAW = load_ed_data()
DF = prepare_ed_df(RAW, CFG)


def _fmt_int(v: float | int | None) -> str:
    if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
        return "—"
    return f"{int(round(v)):,}"


def _fmt_num(v: float | int | None, digits: int = 2) -> str:
    if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
        return "—"
    return f"{v:.{digits}f}"


def _fmt_pct(v: float | int | None, digits: int = 2) -> str:
    if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
        return "—"
    return f"{v:.{digits}f}%"


def _empty_fig(title: str) -> go.Figure:
    fig = go.Figure()
    fig.update_layout(
        title=title,
        template="plotly_white",
        margin=dict(l=10, r=10, t=40, b=10),
        height=260,
    )
    fig.add_annotation(
        text="No data for current filters",
        x=0.5,
        y=0.5,
        xref="paper",
        yref="paper",
        showarrow=False,
        font=dict(color="#6b7280"),
    )
    return fig


def _options_from_col(df: pd.DataFrame, col: str) -> list[dict[str, Any]]:
    if col not in df.columns:
        return []
    vals = (
        df[col]
        .dropna()
        .astype(str)
        .map(str.strip)
        .replace({"": None})
        .dropna()
        .unique()
        .tolist()
    )
    vals = sorted(vals)
    return [{"label": v, "value": v} for v in vals]


def _filter_df(
    df: pd.DataFrame,
    start_date: str | None,
    end_date: str | None,
    acuity_values: list[str] | None,
    nurse_units: list[str] | None,
    encounter_type: str | None,
    reg_type: str | None,
    disch_dispo: str | None,
) -> pd.DataFrame:
    dff = df.copy()

    if start_date:
        dff = dff.loc[dff["ARRIVAL_TM"] >= pd.to_datetime(start_date)]
    if end_date:
        dff = dff.loc[dff["ARRIVAL_TM"] <= pd.to_datetime(end_date)]

    if acuity_values and "ACUITY_NORM" in dff.columns:
        dff = dff.loc[dff["ACUITY_NORM"].isin(acuity_values)]
    if nurse_units and "NURSE_UNIT" in dff.columns:
        dff = dff.loc[dff["NURSE_UNIT"].astype(str).str.strip().isin(nurse_units)]
    if encounter_type and "ENCOUNTER_TYPE" in dff.columns:
        dff = dff.loc[dff["ENCOUNTER_TYPE"].astype(str).str.strip().eq(encounter_type)]
    if reg_type and "REG_TYPE_NORM" in dff.columns:
        dff = dff.loc[dff["REG_TYPE_NORM"].astype(str).str.strip().eq(reg_type)]
    if disch_dispo and CFG.disp_col in dff.columns:
        dff = dff.loc[dff[CFG.disp_col].astype(str).str.strip().eq(disch_dispo)]

    return dff


def _strip_card(label: str, value: str) -> html.Div:
    return html.Div(
        className="strip-card",
        children=[
            html.Div(label, className="strip-label"),
            html.Div(value, className="strip-value"),
        ],
    )


def _kpi_tile(title: str, big: str, sub: str) -> html.Div:
    return html.Div(
        className="kpi-tile",
        children=[
            html.Div(title, className="kpi-title"),
            html.Div(big, className="kpi-number"),
            html.Div(sub, className="kpi-sub"),
        ],
    )


def _compute_kpis(dff: pd.DataFrame) -> dict[str, float]:
    total = float(len(dff))
    admitted_pct = (float(dff["IS_ADMITTED"].mean()) * 100) if total else float("nan")
    lwbs_pct = (float(dff["IS_LWBS"].mean()) * 100) if total else float("nan")
    return72_pct = (float(dff["real72hrRevisit"].mean()) * 100) if total else float("nan")

    # performance thresholds (from screenshot)
    tri_10_pct = (
        float((dff["DOOR_TO_TRIAGE_MIN"] <= 10).mean()) * 100
        if total and "DOOR_TO_TRIAGE_MIN" in dff.columns
        else float("nan")
    )
    doc_30_pct = (
        float((dff["DOOR_TO_DOC_MIN"] <= 30).mean()) * 100
        if total and "DOOR_TO_DOC_MIN" in dff.columns
        else float("nan")
    )
    board_240_pct = (
        float((dff.loc[dff["IS_ADMITTED"], "BOARDING_TIME_MIN"] <= 240).mean()) * 100
        if total and "BOARDING_TIME_MIN" in dff.columns and dff["IS_ADMITTED"].any()
        else float("nan")
    )

    out: dict[str, float] = {
        "total_visits": total,
        "admitted_pct": admitted_pct,
        "lwbs_pct": lwbs_pct,
        "return72_pct": return72_pct,
        "tri_10_pct": tri_10_pct,
        "doc_30_pct": doc_30_pct,
        "board_240_pct": board_240_pct,
        # KPI tiles (median + avg)
        "door_to_doc_med": float(dff["DOOR_TO_DOC_MIN"].median()) if total else float("nan"),
        "door_to_doc_avg": float(dff["DOOR_TO_DOC_MIN"].mean()) if total else float("nan"),
        "door_to_tri_med": float(dff["DOOR_TO_TRIAGE_MIN"].median()) if total else float("nan"),
        "door_to_tri_avg": float(dff["DOOR_TO_TRIAGE_MIN"].mean()) if total else float("nan"),
        "disch_time_med": float(dff["LOS_DISCH_MIN"].median()) if total else float("nan"),
        "disch_time_avg": float(dff["LOS_DISCH_MIN"].mean()) if total else float("nan"),
        "los_med_hr": float(dff["LOS_ALL_HR"].median()) if total else float("nan"),
        "los_avg_hr": float(dff["LOS_ALL_HR"].mean()) if total else float("nan"),
        "board_med_hr": float(dff["BOARDING_TIME_HR"].median()) if total else float("nan"),
        "board_avg_hr": float(dff["BOARDING_TIME_HR"].mean()) if total else float("nan"),
    }
    return out


def _monthly_summary(dff: pd.DataFrame) -> pd.DataFrame:
    if dff.empty:
        return pd.DataFrame(columns=["MONTH"])
    g = dff.groupby("MONTH", as_index=False)
    agg = g.agg(
        door_to_tri_med=("DOOR_TO_TRIAGE_MIN", "median"),
        door_to_doc_med=("DOOR_TO_DOC_MIN", "median"),
        los_med_hr=("LOS_ALL_HR", "median"),
        lwbs_rate=("IS_LWBS", "mean"),
        return72_rate=("real72hrRevisit", "mean"),
    )
    agg["lwbs_rate"] = agg["lwbs_rate"] * 100
    agg["return72_rate"] = agg["return72_rate"] * 100
    return agg


def _fig_monthly_trend(ms: pd.DataFrame) -> go.Figure:
    if ms.empty or "MONTH" not in ms.columns:
        return _empty_fig("Monthly Medians")
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(x=ms["MONTH"], y=ms["door_to_tri_med"], name="Median Door to Triage (min)", mode="lines+markers")
    )
    fig.add_trace(
        go.Scatter(x=ms["MONTH"], y=ms["door_to_doc_med"], name="Median Door to Doctor (min)", mode="lines+markers")
    )
    fig.add_trace(go.Scatter(x=ms["MONTH"], y=ms["los_med_hr"], name="Median LOS (hr)", mode="lines+markers"))
    fig.update_layout(
        template="plotly_white",
        margin=dict(l=10, r=10, t=40, b=10),
        height=260,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0.0),
    )
    return fig


def _fig_physician_counts(dff: pd.DataFrame) -> go.Figure:
    col = "PRIMARY_PHYSICIAN"
    if col not in dff.columns or dff.empty:
        return _empty_fig("Primary Physician Pt Count")
    top = dff[col].astype(str).str.strip().replace({"": None}).dropna().value_counts().head(12)
    if top.empty:
        return _empty_fig("Primary Physician Pt Count")
    fig = px.bar(
        top.sort_values(),
        x=top.sort_values().values,
        y=top.sort_values().index,
        orientation="h",
        labels={"x": "Patients", "y": ""},
    )
    fig.update_layout(
        template="plotly_white",
        margin=dict(l=10, r=10, t=30, b=10),
        height=260,
    )
    fig.update_traces(marker_color="#2563eb")
    return fig


def _fig_reg_type(dff: pd.DataFrame) -> go.Figure:
    col = "REG_TYPE_NORM"
    if col not in dff.columns or dff.empty:
        return _empty_fig("% Reg Type")
    vc = dff[col].astype(str).str.strip().replace({"": None}).dropna().value_counts()
    if vc.empty:
        return _empty_fig("% Reg Type")
    pct = (vc / vc.sum() * 100).round(2)
    pct = pct.head(12)
    fig = px.bar(
        pct.sort_values(ascending=True),
        x=pct.sort_values(ascending=True).values,
        y=pct.sort_values(ascending=True).index,
        orientation="h",
        labels={"x": "%", "y": ""},
    )
    fig.update_layout(template="plotly_white", margin=dict(l=10, r=10, t=30, b=10), height=260)
    fig.update_traces(marker_color="#0ea5e9")
    return fig


def _fig_lwbs_return(ms: pd.DataFrame) -> go.Figure:
    if ms.empty or "MONTH" not in ms.columns:
        return _empty_fig("Monthly LWBS, 72 Hours Return")
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=ms["MONTH"], y=ms["lwbs_rate"], name="LWBS Rate", mode="lines+markers"))
    fig.add_trace(go.Scatter(x=ms["MONTH"], y=ms["return72_rate"], name="72h Return Rate", mode="lines+markers"))
    fig.update_layout(
        template="plotly_white",
        margin=dict(l=10, r=10, t=40, b=10),
        height=260,
        yaxis_title="%",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0.0),
    )
    return fig


app = dash.Dash(__name__, suppress_callback_exceptions=True)
app.title = "ED Performance Dashboard"

acuity_options = _options_from_col(DF, "ACUITY_NORM")
nurse_unit_options = _options_from_col(DF, "NURSE_UNIT")
encounter_type_options = _options_from_col(DF, "ENCOUNTER_TYPE")
reg_type_options = _options_from_col(DF, "REG_TYPE_NORM")
dispo_options = _options_from_col(DF, CFG.disp_col)


app.layout = html.Div(
    className="page",
    children=[
        html.Div(
            className="header-row",
            children=[
                html.Div("ED Performance Dashboard", className="title"),
            ],
        ),
        html.Div(id="top-strip", className="strip"),
        html.Div(
            className="filter-ribbon",
            children=[
                html.Div(
                    className="filters-grid",
                    children=[
                        html.Div(
                            className="filter-box",
                            children=[
                                html.Div("Arrival Date", className="filter-label"),
                                dcc.DatePickerRange(
                                    id="date-picker",
                                    min_date_allowed=DF["ARRIVAL_TM"].min(),
                                    max_date_allowed=DF["ARRIVAL_TM"].max(),
                                    start_date=DF["ARRIVAL_TM"].min(),
                                    end_date=DF["ARRIVAL_TM"].max(),
                                    display_format="M/D/YYYY",
                                ),
                            ],
                        ),
                        html.Div(
                            className="filter-box",
                            children=[
                                html.Div("Acuity Level", className="filter-label"),
                                dcc.Dropdown(
                                    id="acuity-filter",
                                    options=acuity_options,
                                    value=[],
                                    multi=True,
                                    placeholder="Multiple selections",
                                    clearable=True,
                                ),
                            ],
                        ),
                        html.Div(
                            className="filter-box",
                            children=[
                                html.Div("Nurse Unit", className="filter-label"),
                                dcc.Dropdown(
                                    id="nurse-unit-filter",
                                    options=nurse_unit_options,
                                    value=[],
                                    multi=True,
                                    placeholder="Multiple selections",
                                    clearable=True,
                                ),
                            ],
                        ),
                        html.Div(
                            className="filter-box",
                            children=[
                                html.Div("Encounter Type", className="filter-label"),
                                dcc.Dropdown(
                                    id="encounter-filter",
                                    options=encounter_type_options,
                                    value=None,
                                    multi=False,
                                    placeholder="All",
                                    clearable=True,
                                ),
                            ],
                        ),
                        html.Div(
                            className="filter-box",
                            children=[
                                html.Div("Reg Type", className="filter-label"),
                                dcc.Dropdown(
                                    id="regtype-filter",
                                    options=reg_type_options,
                                    value=None,
                                    multi=False,
                                    placeholder="All",
                                    clearable=True,
                                ),
                            ],
                        ),
                        html.Div(
                            className="filter-box",
                            children=[
                                html.Div("Discharge Dispo", className="filter-label"),
                                dcc.Dropdown(
                                    id="dispo-filter",
                                    options=dispo_options,
                                    value=None,
                                    multi=False,
                                    placeholder="All",
                                    clearable=True,
                                ),
                            ],
                        ),
                    ],
                )
            ],
        ),
        html.Div(
            className="kpis",
            children=[
                html.Div(id="kpi-tiles", className="kpi-grid"),
            ],
        ),
        html.Div(
            className="charts-grid",
            children=[
                html.Div(
                    className="card trend",
                    children=[
                        html.Div("Monthly Medians", className="card-title"),
                        dcc.Graph(id="monthly-trend", config={"displayModeBar": False}),
                    ],
                ),
                html.Div(
                    className="card physician",
                    children=[
                        html.Div("Primary Physician Pt Count", className="card-title"),
                        dcc.Graph(id="physician-count", config={"displayModeBar": False}),
                    ],
                ),
                html.Div(
                    className="card reg",
                    children=[
                        html.Div("% Reg Type", className="card-title"),
                        dcc.Graph(id="regtype-chart", config={"displayModeBar": False}),
                    ],
                ),
                html.Div(
                    className="card lwbs",
                    children=[
                        html.Div("Monthly LWBS, 72 Hours Return", className="card-title"),
                        dcc.Graph(id="lwbs-return", config={"displayModeBar": False}),
                    ],
                ),
            ],
        ),
    ],
)


@app.callback(
    [
        Output("top-strip", "children"),
        Output("kpi-tiles", "children"),
        Output("monthly-trend", "figure"),
        Output("physician-count", "figure"),
        Output("regtype-chart", "figure"),
        Output("lwbs-return", "figure"),
    ],
    [
        Input("date-picker", "start_date"),
        Input("date-picker", "end_date"),
        Input("acuity-filter", "value"),
        Input("nurse-unit-filter", "value"),
        Input("encounter-filter", "value"),
        Input("regtype-filter", "value"),
        Input("dispo-filter", "value"),
    ],
)
def update_dashboard(
    start_date: str | None,
    end_date: str | None,
    acuity_values: list[str] | None,
    nurse_units: list[str] | None,
    encounter_type: str | None,
    reg_type: str | None,
    disch_dispo: str | None,
):
    dff = _filter_df(
        DF,
        start_date=start_date,
        end_date=end_date,
        acuity_values=acuity_values,
        nurse_units=nurse_units,
        encounter_type=encounter_type,
        reg_type=reg_type,
        disch_dispo=disch_dispo,
    )

    k = _compute_kpis(dff)

    strip = [
        _strip_card("# of Visits", _fmt_int(k["total_visits"])),
        _strip_card("Tri ≤ 10 Min", _fmt_pct(k["tri_10_pct"], 1)),
        _strip_card("Seen ≤ 30 Min", _fmt_pct(k["doc_30_pct"], 1)),
        _strip_card("Boarding ≤ 240 Min", _fmt_pct(k["board_240_pct"], 1)),
        _strip_card("% admitted", _fmt_pct(k["admitted_pct"], 2)),
        _strip_card("% LWBS", _fmt_pct(k["lwbs_pct"], 2)),
        _strip_card("72 Hr Return", _fmt_pct(k["return72_pct"], 2)),
    ]

    tiles = [
        _kpi_tile("Door to Doc (Med) (Min)", _fmt_num(k["door_to_doc_med"], 2), f"AVG: {_fmt_num(k['door_to_doc_avg'], 2)}"),
        _kpi_tile("Door to Tri (Med) (Min)", _fmt_num(k["door_to_tri_med"], 2), f"AVG: {_fmt_num(k['door_to_tri_avg'], 2)}"),
        _kpi_tile("Disch. Time (Med) (Min)", _fmt_num(k["disch_time_med"], 2), f"AVG: {_fmt_num(k['disch_time_avg'], 2)}"),
        _kpi_tile("LOS (Med) (Hour)", _fmt_num(k["los_med_hr"], 2), f"AVG: {_fmt_num(k['los_avg_hr'], 2)}"),
        _kpi_tile("Boarding Time (Med) (Hour)", _fmt_num(k["board_med_hr"], 2), f"AVG: {_fmt_num(k['board_avg_hr'], 2)}"),
    ]

    ms = _monthly_summary(dff)
    return (
        strip,
        tiles,
        _fig_monthly_trend(ms),
        _fig_physician_counts(dff),
        _fig_reg_type(dff),
        _fig_lwbs_return(ms),
    )


if __name__ == "__main__":
    app.run_server(debug=True, port=8051)




