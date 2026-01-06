from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Iterable

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class EdConfig:
    start: pd.Timestamp = pd.Timestamp("2025-01-01")
    end: pd.Timestamp = pd.Timestamp("2025-12-31 23:59:59")
    mrn_col: str = "MRN"
    disp_col: str = "DISCH_DISPOSITION"
    target_disp_value: str = "alive and discharged with approval"
    revisit_hours: int = 72
    ucc_unit: str = "Family Med Walk-in-R"

    # Thresholds for cleaning
    max_los_admitted_days: int = 14
    max_los_discharged_hours: int = 48
    max_door_to_doc_hours: int = 24
    duplicate_window_minutes: int = 15

    # REG_TYPE classifications
    protocol_types: frozenset[str] = frozenset(
        {
            "Royal Family",
            "Royal Dependents",
            "Administrative",
            "Ministers and their dependents",
            "Excellency And Their Dependents",
            "Shoura Council and their dependent",
            "Diplomats and their dependents",
        }
    )
    family_health_types: frozenset[str] = frozenset(
        {
            "Employee",
            "Dependent",
            "Retired Emp'S_Dependent",
        }
    )


def load_ed_data() -> pd.DataFrame:
    """
    Load ED data for the dashboard.

    Priority:
    1) ED_DATA_CSV env var (path to CSV)
    2) /workspace/data/ed_visits.csv
    3) Generate synthetic sample data with the expected schema.
    """
    env_path = os.environ.get("ED_DATA_CSV", "").strip()
    if env_path and os.path.exists(env_path):
        return pd.read_csv(env_path)

    default_path = "/workspace/data/ed_visits.csv"
    if os.path.exists(default_path):
        return pd.read_csv(default_path)

    return generate_sample_ed_data()


def _coerce_datetime(df: pd.DataFrame, cols: Iterable[str]) -> pd.DataFrame:
    for c in cols:
        if c in df.columns:
            df[c] = pd.to_datetime(df[c], errors="coerce")
    return df


def prepare_ed_df(df_raw: pd.DataFrame, cfg: EdConfig | None = None) -> pd.DataFrame:
    """
    Apply the KPI equations and cleaning logic you provided.
    Returns a copy with derived fields used by the dashboard.
    """
    cfg = cfg or EdConfig()
    df = df_raw.copy()

    # Ensure datetimes
    timestamp_cols = [
        "ARRIVE_DT_TM",
        "CHECKIN_DT_TM",
        "REG_DT_TM",
        "TRIAGE_DATE",
        "DR_EXAM_DATE",
        "BIRTH_DT_TM",
        "ORIG_ORDER_DT_TM",
        "DEPART_DT_TM",
        "DISCH_DT_TM",
        "CHECKOUT_DT_TM",
        "ENCNTR_COMPLETE_DT_TM",
    ]
    df = _coerce_datetime(df, timestamp_cols)

    # Scrub far-future sentinels
    for c in ["CHECKOUT_DT_TM", "DISCH_DT_TM", "DEPART_DT_TM", "ENCNTR_COMPLETE_DT_TM"]:
        if c in df.columns:
            df.loc[df[c] >= pd.Timestamp("2090-01-01"), c] = pd.NaT

    # Create ARRIVAL_TM
    arr_cols = [c for c in ["ARRIVE_DT_TM", "CHECKIN_DT_TM", "REG_DT_TM"] if c in df.columns]
    if not arr_cols:
        raise ValueError(
            "Missing arrival columns. Provide at least one of ARRIVE_DT_TM, CHECKIN_DT_TM, REG_DT_TM."
        )
    df["ARRIVAL_TM"] = df[arr_cols].min(axis=1, skipna=True)

    # Duplicate detection (per your code: uses ARRIVE_DT_TM)
    if cfg.mrn_col in df.columns and "ARRIVE_DT_TM" in df.columns:
        df = df.sort_values([cfg.mrn_col, "ARRIVE_DT_TM"]).reset_index(drop=True)
        df["prev_arrival_same_mrn"] = df.groupby(cfg.mrn_col)["ARRIVE_DT_TM"].shift(1)
        df["minutes_since_prev"] = (
            (df["ARRIVE_DT_TM"] - df["prev_arrival_same_mrn"]).dt.total_seconds() / 60
        )
        duplicates = (df["minutes_since_prev"] >= 0) & (
            df["minutes_since_prev"] <= cfg.duplicate_window_minutes
        )
        df = df.loc[~duplicates].copy()
        df = df.drop(columns=["prev_arrival_same_mrn", "minutes_since_prev"])
    else:
        df = df.sort_values(["ARRIVAL_TM"]).reset_index(drop=True)

    # Filter date range
    df = df.loc[(df["ARRIVAL_TM"] >= cfg.start) & (df["ARRIVAL_TM"] <= cfg.end)].copy()

    # Month label
    df["MONTH"] = df["ARRIVAL_TM"].dt.to_period("M").astype(str)

    # UCC exclusion
    if "NURSE_UNIT" in df.columns:
        df["IS_UCC"] = df["NURSE_UNIT"].astype(str).str.strip().eq(cfg.ucc_unit)
        df = df.loc[~df["IS_UCC"]].copy()
    else:
        df["IS_UCC"] = False

    # Admitted indicator
    df["IS_ADMITTED"] = df["ORIG_ORDER_DT_TM"].notna() if "ORIG_ORDER_DT_TM" in df.columns else False

    # Acuity
    if "ACUITY_LEVEL" in df.columns:
        df["ACUITY_NORM"] = df["ACUITY_LEVEL"].astype(str).str.strip()
        # Non-capturing group avoids pandas warning about match groups
        df["IS_LOWER_ACUITY"] = df["ACUITY_NORM"].str.contains(
            r"^(?:4-Less Urgent|5-Nonurgent|4-|5-)",
            case=False,
            na=False,
            regex=True,
        )
    else:
        df["ACUITY_NORM"] = None
        df["IS_LOWER_ACUITY"] = False

    # REG_TYPE classifications
    if "REG_TYPE" in df.columns:
        df["REG_TYPE_NORM"] = df["REG_TYPE"].astype(str).str.strip()
        df["IS_PROTOCOL"] = df["REG_TYPE_NORM"].isin(cfg.protocol_types)
        df["IS_FAMILY_HEALTH"] = df["REG_TYPE_NORM"].isin(cfg.family_health_types)
    else:
        df["REG_TYPE_NORM"] = None
        df["IS_PROTOCOL"] = False
        df["IS_FAMILY_HEALTH"] = False

    # LOS/Boarding calculations using DEPART_DT_TM (per your note)
    if "DEPART_DT_TM" not in df.columns:
        df["DEPART_DT_TM"] = pd.NaT

    df["LOS_ALL_MIN"] = (df["DEPART_DT_TM"] - df["ARRIVAL_TM"]).dt.total_seconds() / 60
    df["LOS_ALL_MIN"] = df["LOS_ALL_MIN"].where(df["LOS_ALL_MIN"] >= 0)

    df["LOS_DISCH_MIN"] = df["LOS_ALL_MIN"].where(~df["IS_ADMITTED"])
    df["LOS_ADMIT_MIN"] = df["LOS_ALL_MIN"].where(df["IS_ADMITTED"])

    df["BOARDING_TIME_MIN"] = np.nan
    if "ORIG_ORDER_DT_TM" in df.columns:
        df["BOARDING_TIME_MIN"] = (df["DEPART_DT_TM"] - df["ORIG_ORDER_DT_TM"]).dt.total_seconds() / 60
        df["BOARDING_TIME_MIN"] = df["BOARDING_TIME_MIN"].where(
            (df["IS_ADMITTED"]) & (df["BOARDING_TIME_MIN"] >= 0)
        )

    # Door-to-doctor and triage
    df["DOOR_TO_DOC_MIN"] = np.nan
    if "DR_EXAM_DATE" in df.columns:
        df["DOOR_TO_DOC_MIN"] = (df["DR_EXAM_DATE"] - df["ARRIVAL_TM"]).dt.total_seconds() / 60
        df["DOOR_TO_DOC_MIN"] = df["DOOR_TO_DOC_MIN"].where(df["DOOR_TO_DOC_MIN"] >= 0)

    df["DOOR_TO_TRIAGE_MIN"] = np.nan
    if "TRIAGE_DATE" in df.columns:
        df["DOOR_TO_TRIAGE_MIN"] = (df["TRIAGE_DATE"] - df["ARRIVAL_TM"]).dt.total_seconds() / 60
        df["DOOR_TO_TRIAGE_MIN"] = df["DOOR_TO_TRIAGE_MIN"].where(df["DOOR_TO_TRIAGE_MIN"] >= 0)

    # Clean extreme values
    extreme_admit = df["LOS_ADMIT_MIN"] > (cfg.max_los_admitted_days * 24 * 60)
    extreme_disch = df["LOS_DISCH_MIN"] > (cfg.max_los_discharged_hours * 60)
    extreme_door = df["DOOR_TO_DOC_MIN"] > (cfg.max_door_to_doc_hours * 60)
    df.loc[extreme_admit, "LOS_ADMIT_MIN"] = np.nan
    df.loc[extreme_disch, "LOS_DISCH_MIN"] = np.nan
    df.loc[extreme_door, "DOOR_TO_DOC_MIN"] = np.nan

    # LWBS
    if cfg.disp_col in df.columns:
        df["DISCH_DISPOSITION_NORM"] = df[cfg.disp_col].astype(str).str.strip().str.lower()
        lwbs_patterns = [
            "left without being seen",
            "lwbs",
            "left before triage",
            "left before treatment",
        ]
        df["IS_LWBS"] = df["DISCH_DISPOSITION_NORM"].str.contains("|".join(lwbs_patterns), na=False)
    else:
        df["DISCH_DISPOSITION_NORM"] = None
        df["IS_LWBS"] = False

    # 72-hour revisits
    df["is_discharged_ok"] = df["DISCH_DISPOSITION_NORM"].eq(cfg.target_disp_value.lower())
    if cfg.mrn_col in df.columns:
        df = df.sort_values([cfg.mrn_col, "ARRIVAL_TM"]).reset_index(drop=True)
        df["prev_arrival"] = df.groupby(cfg.mrn_col)["ARRIVAL_TM"].shift(1)
        df["prev_discharge_ok"] = (
            df.groupby(cfg.mrn_col)["is_discharged_ok"].shift(1).fillna(False).astype(bool)
        )
        df["hours_since_prev"] = (df["ARRIVAL_TM"] - df["prev_arrival"]).dt.total_seconds() / 3600
        df["real72hrRevisit"] = (
            df["prev_discharge_ok"]
            & df["hours_since_prev"].ge(0)
            & df["hours_since_prev"].le(cfg.revisit_hours)
            & df["prev_arrival"].ge(cfg.start)
        ).astype(int)
    else:
        df["prev_arrival"] = pd.NaT
        df["prev_discharge_ok"] = False
        df["hours_since_prev"] = np.nan
        df["real72hrRevisit"] = 0

    # Convenience metric columns (hours)
    df["LOS_ALL_HR"] = df["LOS_ALL_MIN"] / 60
    df["LOS_DISCH_HR"] = df["LOS_DISCH_MIN"] / 60
    df["LOS_ADMIT_HR"] = df["LOS_ADMIT_MIN"] / 60
    df["BOARDING_TIME_HR"] = df["BOARDING_TIME_MIN"] / 60

    return df


def generate_sample_ed_data(n: int = 25000, seed: int = 7) -> pd.DataFrame:
    """
    Synthetic dataset with the schema used by `prepare_ed_df`.
    This is only used when no CSV is provided.
    """
    rng = np.random.default_rng(seed)

    start = pd.Timestamp("2025-01-01")
    end = pd.Timestamp("2025-12-31 23:00:00")
    arrivals = pd.to_datetime(
        rng.integers(start.value // 10**9, end.value // 10**9, size=n), unit="s"
    )
    arrivals = arrivals.floor("min")

    mrns = rng.integers(10_000_000, 99_999_999, size=n).astype(str)

    nurse_units = rng.choice(
        ["Adult", "Peds", "Resus", "FastTrack", "Family Med Walk-in-R"], size=n, p=[0.35, 0.15, 0.1, 0.3, 0.1]
    )
    acuity = rng.choice(
        ["1-Resuscitation", "2-Emergent", "3-Urgent", "4-Less Urgent", "5-Nonurgent"],
        size=n,
        p=[0.03, 0.18, 0.44, 0.28, 0.07],
    )
    encounter_type = rng.choice(["Adult", "Pediatric"], size=n, p=[0.78, 0.22])
    reg_type = rng.choice(
        [
            "Ordinary",
            "Employee",
            "Dependent",
            "Royal Family",
            "Administrative",
            "Donor",
            "SDT",
            "Excellency And Their Dependents",
        ],
        size=n,
        p=[0.65, 0.08, 0.07, 0.02, 0.06, 0.04, 0.04, 0.04],
    )

    # Process times
    door_to_triage = rng.gamma(shape=2.0, scale=4.0, size=n)  # minutes
    door_to_doc = rng.gamma(shape=2.2, scale=9.0, size=n)  # minutes

    admitted = rng.random(n) < 0.2
    order_delay = rng.gamma(shape=2.0, scale=60.0, size=n)  # minutes after arrival
    orig_order = pd.to_datetime(arrivals + pd.to_timedelta(order_delay, unit="m"))
    orig_order = pd.Series(orig_order).where(admitted, pd.NaT)

    # LOS depends on disposition
    los_disch = rng.gamma(shape=3.0, scale=70.0, size=n)  # minutes
    los_admit = rng.gamma(shape=3.5, scale=120.0, size=n)  # minutes
    los_all = np.where(admitted, los_admit, los_disch)
    depart = pd.to_datetime(arrivals + pd.to_timedelta(los_all, unit="m"))

    # Boarding = depart - orig_order (admitted)
    # Create some long boarders
    extra_board = rng.gamma(shape=1.5, scale=80.0, size=n)
    depart = pd.Series(depart)
    depart.loc[admitted] = pd.to_datetime(orig_order.loc[admitted] + pd.to_timedelta(extra_board[admitted], unit="m"))
    depart = depart.to_numpy(dtype="datetime64[ns]")

    triage_dt = pd.to_datetime(arrivals + pd.to_timedelta(door_to_triage, unit="m"))
    doc_dt = pd.to_datetime(arrivals + pd.to_timedelta(door_to_doc, unit="m"))

    # Disposition / LWBS / revisit
    disp = np.array(["alive and discharged with approval"] * n, dtype=object)
    lwbs = rng.random(n) < 0.02
    disp[lwbs] = "left without being seen"
    disp[admitted] = "admitted"

    # Fake physician names for leaderboard
    physicians = rng.choice(
        [
            "Alghamdi, Adel",
            "Alsaleh, Ahmad",
            "Imtiaz, Mohammad",
            "TAWFIK, MARWAN",
            "Alarrab, Aya",
            "BUGSHAN, A.",
            "Mujtaba, Salman",
            "Babar, Sultan",
            "Pasha, Farooq",
            "SABEI, ISMAIL",
            "Qureshi, Muhammad",
        ],
        size=n,
        p=[0.1, 0.08, 0.08, 0.1, 0.08, 0.08, 0.1, 0.1, 0.1, 0.1, 0.08],
    )

    df = pd.DataFrame(
        {
            "MRN": mrns,
            "ARRIVE_DT_TM": arrivals,
            "CHECKIN_DT_TM": arrivals + pd.to_timedelta(rng.integers(0, 6, size=n), unit="m"),
            "REG_DT_TM": arrivals + pd.to_timedelta(rng.integers(0, 10, size=n), unit="m"),
            "TRIAGE_DATE": triage_dt,
            "DR_EXAM_DATE": doc_dt,
            "ORIG_ORDER_DT_TM": orig_order,
            "DEPART_DT_TM": depart,
            "NURSE_UNIT": nurse_units,
            "ACUITY_LEVEL": acuity,
            "ENCOUNTER_TYPE": encounter_type,
            "REG_TYPE": reg_type,
            "DISCH_DISPOSITION": disp,
            "PRIMARY_PHYSICIAN": physicians,
        }
    )

    return df

