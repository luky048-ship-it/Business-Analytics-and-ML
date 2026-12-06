"""Shared helpers for the HW3 process-mining pipeline.

Every path is anchored to this file: no Path.cwd(), no absolute paths.
All definitions and thresholds come from config.json.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parents[1]  # .../HW3_ProcessMining
ARTIFACTS = BASE / "artifacts"
SILVER = ARTIFACTS / "silver"
GOLD = ARTIFACTS / "gold"
CONFIG_PATH = BASE / "config.json"
EVENTS_PATH = ARTIFACTS / "events.parquet"


# ---------------------------------------------------------------------------
# config / io
# ---------------------------------------------------------------------------
def load_config(path: Path | None = None) -> dict[str, Any]:
    import json

    with open(path or CONFIG_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def ensure_dirs() -> None:
    SILVER.mkdir(parents=True, exist_ok=True)
    GOLD.mkdir(parents=True, exist_ok=True)


def _dt_seconds(idx: pd.DatetimeIndex) -> np.ndarray:
    """Seconds since epoch for a (tz-naive or tz-aware) DatetimeIndex."""
    return idx.to_numpy(dtype="datetime64[us]").astype("int64") / 1_000_000.0


def _parse_hhmm(value: str) -> float:
    hour, minute = value.split(":")
    return int(hour) + int(minute) / 60.0


# ---------------------------------------------------------------------------
# events
# ---------------------------------------------------------------------------
def standardize_events(df: pd.DataFrame, cfg: dict[str, Any]) -> pd.DataFrame:
    """Add canonical case_id/activity/ts/resource/lifecycle/origin columns.

    Supports external logs that only provide the 5 core fields
    (case_id, activity, ts, resource, lifecycle) by inferring origin from
    configured instant_marker_prefixes when the origin column is absent.
    """
    cols = cfg["columns"]
    out = df.copy()
    out["case_id"] = out[cols["case_id"]].astype(str)
    out["activity"] = out[cols["activity"]].astype(str)
    out["ts"] = pd.to_datetime(out[cols["ts"]], utc=True)
    out["resource"] = out[cols["resource"]].astype(str)
    out["lifecycle"] = out[cols["lifecycle"]].astype(str)
    origin_col = cols.get("origin", "EventOrigin")
    if origin_col in out.columns:
        out["origin"] = out[origin_col].astype(str)
    else:
        prefixes = tuple(cfg["instances"]["instant_marker_prefixes"])
        wf_origin = cfg["instances"]["source_origin"]
        out["origin"] = np.where(
            out["activity"].str.startswith(prefixes), "Marker", wf_origin
        )
    return out


def assert_contract(df: pd.DataFrame, cfg: dict[str, Any]) -> None:
    """Hard checks for the BPI Challenge 2017 contract from config.json."""
    contract = cfg.get("contract", {})
    if not contract.get("enforce", False):
        print("contract: enforcement disabled")
        return

    cols = cfg["columns"]
    checks: list[tuple[str, Any, Any]] = []

    def check(name: str, actual: Any, expected: Any) -> None:
        ok = actual == expected
        checks.append((name, actual, expected))
        if not ok:
            raise AssertionError(
                f"contract mismatch: {name}: {actual!r} != {expected!r}"
            )

    check("n_columns", len(df.columns), contract["n_columns"])
    missing = set(contract["required_columns"]) - set(df.columns)
    if missing:
        raise AssertionError(f"contract mismatch: missing columns {sorted(missing)}")

    check("n_events", len(df), contract["n_events"])
    check("n_cases", df[cols["case_id"]].nunique(), contract["n_cases"])
    check("n_activities", df[cols["activity"]].nunique(), contract["n_activities"])
    check("n_resources", df[cols["resource"]].nunique(), contract["n_resources"])

    g = df.groupby(cols["case_id"])[cols["ts"]]
    dur_h = (g.max() - g.min()).dt.total_seconds() / 3600
    check(
        "median_case_duration_h",
        round(float(dur_h.median()), 1),
        contract["median_case_duration_h"],
    )

    system_resource = cfg["system_resources"][0]
    u1 = df[cols["resource"]].eq(system_resource)
    check("user_1_events", int(u1.sum()), contract["user_1_events"])
    check("user_1_share", round(float(u1.mean()), 4), contract["user_1_share"])

    terminal = cfg["terminal_states"]
    present = (
        df[df[cols["activity"]].isin(terminal)]
        .groupby(cols["case_id"])[cols["activity"]]
        .agg(set)
    )
    for state, expected in contract["terminal_counts"].items():
        actual = int(present.map(lambda s, st=state: st in s).sum())
        check(f"terminal_{state}", actual, expected)
    check(
        "censored_cases",
        df[cols["case_id"]].nunique() - len(present),
        contract["censored_cases"],
    )

    offer_create = cfg["activities"]["offer_create"]
    check(
        "offer_create_events",
        int((df[cols["activity"]] == offer_create).sum()),
        contract["offer_create_events"],
    )

    wc = cfg["activities"]["w_complete_activity"]
    schedule = cfg["lifecycle"]["schedule"]
    wc_sched = int(
        ((df[cols["activity"]] == wc) & (df[cols["lifecycle"]] == schedule)).sum()
    )
    check(
        "w_complete_schedule_events", wc_sched, contract["w_complete_schedule_events"]
    )

    print(f"contract: OK ({len(checks)} checks)")
    for name, actual, expected in checks:
        print(f"  {name}: {actual} == {expected}")


def read_events(cfg: dict[str, Any], path: Path | None = None) -> pd.DataFrame:
    raw = pd.read_parquet(path or EVENTS_PATH)
    assert_contract(raw, cfg)
    df = standardize_events(raw, cfg)
    return df.sort_values(["case_id", "ts"], kind="mergesort").reset_index(drop=True)


# ---------------------------------------------------------------------------
# working window
# ---------------------------------------------------------------------------
def work_overlap_seconds(
    ts_from: pd.Series, ts_to: pd.Series, cfg: dict[str, Any]
) -> np.ndarray:
    """Exact overlap of [ts_from, ts_to) with the configured local working window.

    The window is a set of whole local calendar days (weekdays) and two local
    clock times.  Converting to local naive timestamps first makes the day
    arithmetic calendar-based, so DST days keep a 10-hour window.
    """
    window = cfg["working_window"]
    weekdays = list(window["weekdays"])
    start_h = _parse_hhmm(window["start"])
    end_h = _parse_hhmm(window["end"])
    weekmask = "".join("1" if i in weekdays else "0" for i in range(7))

    a = pd.DatetimeIndex(ts_from).tz_convert(cfg["timezone"]).tz_localize(None)
    b = pd.DatetimeIndex(ts_to).tz_convert(cfg["timezone"]).tz_localize(None)
    if len(a) != len(b):
        raise ValueError("ts_from and ts_to must have the same length")
    if (b < a).any():
        raise ValueError("ts_to < ts_from in work_overlap_seconds")

    a_s = _dt_seconds(a)
    b_s = _dt_seconds(b)
    ad = a.normalize()
    bd = b.normalize()
    same = np.asarray(ad == bd)
    out = np.zeros(len(a), dtype="float64")

    if same.any():
        idx = np.flatnonzero(same)
        day = ad[idx]
        lo = np.maximum(a_s[idx], _dt_seconds(day + pd.Timedelta(hours=start_h)))
        hi = np.minimum(b_s[idx], _dt_seconds(day + pd.Timedelta(hours=end_h)))
        overlap = np.maximum(0.0, hi - lo)
        is_workday = np.isin(np.asarray(day.day_of_week), weekdays)
        out[idx] = np.where(is_workday, overlap, 0.0)

    idx = np.flatnonzero(~same)
    if len(idx):
        ad2, bd2 = ad[idx], bd[idx]
        a2_s, b2_s = a_s[idx], b_s[idx]

        first_lo = np.maximum(a2_s, _dt_seconds(ad2 + pd.Timedelta(hours=start_h)))
        first_hi = np.minimum(b2_s, _dt_seconds(ad2 + pd.Timedelta(hours=end_h)))
        first = np.maximum(0.0, first_hi - first_lo)
        first = np.where(np.isin(np.asarray(ad2.day_of_week), weekdays), first, 0.0)

        last_lo = np.maximum(a2_s, _dt_seconds(bd2 + pd.Timedelta(hours=start_h)))
        last_hi = np.minimum(b2_s, _dt_seconds(bd2 + pd.Timedelta(hours=end_h)))
        last = np.maximum(0.0, last_hi - last_lo)
        last = np.where(np.isin(np.asarray(bd2.day_of_week), weekdays), last, 0.0)

        start_d = (ad2 + pd.Timedelta(days=1)).to_numpy().astype("datetime64[D]")
        end_d = bd2.to_numpy().astype("datetime64[D]")
        full_days = np.busday_count(start_d, end_d, weekmask=weekmask)
        full = full_days * (end_h - start_h) * 3600.0

        out[idx] = first + last + full

    return out


def union_active_seconds(segments: pd.DataFrame, cases: pd.DataFrame) -> pd.Series:
    """Wall-clock seconds with at least one active human segment per case.

    Summing segment durations double-counts parallel work items.  For
    flow_efficiency we need the union of [t_start, min(t_end, t_decision))
    intervals.  Censored cases are clipped at t_last (their decision is unknown).
    """
    s = segments.merge(
        cases[["case_id", "t_decision", "censored"]],
        on="case_id",
        how="left",
        validate="many_to_one",
    )
    s["t_end_clip"] = s["t_end"]
    mask = (~s["censored"]) & (s["t_decision"] < s["t_end_clip"])
    s.loc[mask, "t_end_clip"] = s.loc[mask, "t_decision"]
    s = s[s["t_start"] < s["t_end_clip"]].copy()
    if s.empty:
        return pd.Series(dtype="float64", name="active_union_s")

    s = s.sort_values(["case_id", "t_start", "t_end_clip"], kind="mergesort")
    s["cum_max_end"] = s.groupby("case_id", sort=False)["t_end_clip"].cummax()
    s["prev_cum_max_end"] = s.groupby("case_id", sort=False)["cum_max_end"].shift()
    s["new_group"] = s["prev_cum_max_end"].isna() | (
        s["t_start"] > s["prev_cum_max_end"]
    )
    s["group_id"] = s.groupby("case_id", sort=False)["new_group"].cumsum()

    merged = s.groupby(["case_id", "group_id"], sort=False).agg(
        start=("t_start", "min"),
        end=("cum_max_end", "max"),
    )
    merged["active_s"] = (merged["end"] - merged["start"]).dt.total_seconds()
    return merged.groupby("case_id")["active_s"].sum().rename("active_union_s")


# ---------------------------------------------------------------------------
# interval classification
# ---------------------------------------------------------------------------
def classify_wait_kind(df: pd.DataFrame, cfg: dict[str, Any]) -> pd.Series:
    """Exhaustive, mutually exclusive classification by the left event.

    Required columns: is_system_from, activity_from, lifecycle_from.
    Order: system_cycle -> marker_gap -> active_work -> wait_employee ->
    wait_client_call -> pause_other -> after_complete.
    """
    spec = cfg["wait_kind"]
    is_system = df["is_system_from"].to_numpy(dtype=bool)
    activity = df["activity_from"].astype(str).to_numpy()
    lifecycle = df["lifecycle_from"].astype(str).to_numpy()

    marker = np.array(
        [a.startswith(tuple(spec["marker_prefixes"])) for a in activity], dtype=bool
    )
    active = np.isin(lifecycle, spec["active_lifecycles"])
    employee = lifecycle == spec["employee_wait_lifecycle"]
    call = np.isin(activity, spec["call_activities"])
    client = np.isin(lifecycle, spec["client_wait_lifecycles"]) & call
    pause = np.isin(lifecycle, spec["pause_lifecycles"])
    complete = lifecycle == spec["complete_lifecycle"]

    out = np.full(len(df), "", dtype=object)
    out[is_system] = "system_cycle"
    out[(out == "") & marker] = "marker_gap"
    out[(out == "") & active] = "active_work"
    out[(out == "") & employee] = "wait_employee"
    out[(out == "") & client] = "wait_client_call"
    out[(out == "") & pause] = "pause_other"
    out[(out == "") & complete] = "after_complete"

    unclassified = out == ""
    if unclassified.any():
        bad = (
            df.loc[unclassified, ["activity_from", "lifecycle_from"]]
            .drop_duplicates()
            .head(20)
        )
        raise AssertionError(f"unclassified intervals:\n{bad.to_string(index=False)}")

    return pd.Series(out, index=df.index, name="wait_kind")


# ---------------------------------------------------------------------------
# reporting
# ---------------------------------------------------------------------------
def print_wait_kind_breakdown(intervals: pd.DataFrame, cfg: dict[str, Any]) -> None:
    grouped = intervals.groupby("wait_kind").agg(
        n=("gap_s", "size"),
        gap_h=("gap_s", lambda s: float(s.sum()) / 3600.0),
        median_h=("gap_s", lambda s: float(s.median()) / 3600.0),
        work_h=("work_s", lambda s: float(s.sum()) / 3600.0),
    )
    total = grouped["gap_h"].sum()
    grouped["share"] = grouped["gap_h"] / total
    grouped["nonwork_share"] = 1.0 - grouped["work_h"] / grouped["gap_h"]
    grouped = grouped.reindex(cfg["wait_kind"]["values"]).fillna(0.0)
    print(grouped.round(4).to_string())
    print(f"total gap_h: {total:,.1f}; share sum: {grouped['share'].sum():.6f}")
