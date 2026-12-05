"""02_silver: build instances, segments and intervals from events.parquet.

Grain:
  instances  one work item per (case_id, activity, instance_no); boundary is
             the schedule event of that activity inside the case.
  segments   one continuous piece of work by one resource: start/resume ->
             next event of the same instance.
  intervals  one interval between adjacent case events, clipped at
             t_decision for non-censored cases (so the class sum equals
             lead_decision) and at t_last for censored cases.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import numpy as np
import pandas as pd

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
common = importlib.import_module("00_common")


# ---------------------------------------------------------------------------
# case times
# ---------------------------------------------------------------------------
def build_case_times(events: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    g = events.groupby("case_id", sort=True)["ts"]
    t0 = g.min().rename("t0")
    t_last = g.max().rename("t_last")
    terminal = events[events["activity"].isin(cfg["terminal_states"])]
    t_decision = terminal.groupby("case_id", sort=True)["ts"].min().rename("t_decision")
    cases = pd.concat([t0, t_last, t_decision], axis=1).reset_index()
    cases["censored"] = cases["t_decision"].isna()
    return cases


# ---------------------------------------------------------------------------
# instances + segments
# ---------------------------------------------------------------------------
def build_segments(w: pd.DataFrame, cfg: dict) -> tuple[pd.DataFrame, int]:
    lc = cfg["lifecycle"]
    key = ["case_id", "activity", "instance_no"]
    w = w.sort_values(key + ["ts"], kind="mergesort").copy()
    w["next_ts"] = w.groupby(key, sort=False)["ts"].shift(-1)

    seg = w[w["lifecycle"].isin(lc["active"])].copy()
    seg["t_start"] = seg["ts"]
    seg["t_end"] = seg["next_ts"]
    open_end = seg["t_end"].isna()
    seg.loc[open_end, "t_end"] = seg.loc[open_end, "t_start"]
    seg["active_s"] = (seg["t_end"] - seg["t_start"]).dt.total_seconds()
    seg["is_system"] = seg["resource"].isin(cfg["system_resources"])

    if (seg["active_s"] < 0).any():
        raise AssertionError("negative segment duration")

    out = seg[
        [
            "case_id",
            "activity",
            "instance_no",
            "resource",
            "t_start",
            "t_end",
            "active_s",
            "is_system",
        ]
    ].reset_index(drop=True)
    return out, int(open_end.sum())


def build_instances_and_segments(
    events: pd.DataFrame, cfg: dict
) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    lc = cfg["lifecycle"]
    origin = cfg["instances"]["source_origin"]
    w = events[events["origin"] == origin].copy()
    w = w.sort_values(["case_id", "activity", "ts"], kind="mergesort").reset_index(
        drop=True
    )

    w["is_system"] = w["resource"].isin(cfg["system_resources"])
    w["is_schedule"] = w["lifecycle"].eq(lc["schedule"]).astype("int64")
    w["instance_no"] = w.groupby(["case_id", "activity"], sort=False)[
        "is_schedule"
    ].cumsum()
    if (w["instance_no"] == 0).any():
        raise AssertionError("workflow event before the first schedule")

    key = ["case_id", "activity", "instance_no"]
    first = w.groupby(key, sort=False).head(1)
    if not first["lifecycle"].eq(lc["schedule"]).all():
        bad = first[~first["lifecycle"].eq(lc["schedule"])].head(10)
        raise AssertionError(
            f"instance does not start with schedule:\n{bad.to_string(index=False)}"
        )

    seg, open_end = build_segments(w, cfg)

    g = w.groupby(key, sort=False)
    inst = g.agg(
        t_schedule=("ts", "min"),
        t_end=("ts", "max"),
        n_events=("ts", "size"),
        is_system_only=("is_system", "all"),
    ).reset_index()

    active = w[w["lifecycle"].isin(lc["active"])]
    first_start = (
        active.groupby(key, sort=False)["ts"]
        .min()
        .rename("t_first_start")
        .reset_index()
    )
    inst = inst.merge(first_start, on=key, how="left")

    seg_agg = (
        seg.groupby(key, sort=False)
        .agg(
            active_s=("active_s", "sum"),
            n_segments=("active_s", "size"),
        )
        .reset_index()
    )
    inst = inst.merge(seg_agg, on=key, how="left")
    inst["active_s"] = inst["active_s"].fillna(0.0)
    inst["n_segments"] = inst["n_segments"].fillna(0).astype("int64")

    human = w[~w["is_system"]]
    n_res = (
        human.groupby(key, sort=False)["resource"]
        .nunique()
        .rename("n_resources")
        .reset_index()
    )
    inst = inst.merge(n_res, on=key, how="left")
    inst["n_resources"] = inst["n_resources"].fillna(0).astype("int64")

    last = (
        w.groupby(key, sort=False)
        .tail(1)[key + ["lifecycle"]]
        .rename(columns={"lifecycle": "end_reason"})
    )
    inst = inst.merge(last, on=key, how="left")

    inst["queue_s"] = (inst["t_first_start"] - inst["t_schedule"]).dt.total_seconds()
    inst["span_s"] = (inst["t_end"] - inst["t_schedule"]).dt.total_seconds()

    cols = [
        "case_id",
        "activity",
        "instance_no",
        "t_schedule",
        "t_first_start",
        "t_end",
        "end_reason",
        "queue_s",
        "span_s",
        "active_s",
        "n_events",
        "n_segments",
        "n_resources",
        "is_system_only",
    ]
    inst = (
        inst[cols]
        .sort_values(["case_id", "activity", "instance_no"], kind="mergesort")
        .reset_index(drop=True)
    )
    return inst, seg, open_end


# ---------------------------------------------------------------------------
# intervals
# ---------------------------------------------------------------------------
def build_intervals(
    events: pd.DataFrame, cases: pd.DataFrame, cfg: dict
) -> pd.DataFrame:
    df = events.sort_values(["case_id", "ts"], kind="mergesort").copy()
    df["ts_to"] = df.groupby("case_id", sort=False)["ts"].shift(-1)
    df["activity_to"] = df.groupby("case_id", sort=False)["activity"].shift(-1)
    df = df.dropna(subset=["ts_to"]).copy()
    df = df.merge(
        cases[["case_id", "t0", "t_last", "t_decision", "censored"]],
        on="case_id",
        how="left",
        validate="many_to_one",
    )

    cutoff = df["t_decision"].where(~df["censored"], df["t_last"])
    df = df[df["ts"] < cutoff].copy()
    df["ts_to"] = pd.Series(
        np.minimum(df["ts_to"].to_numpy(), cutoff.loc[df.index].to_numpy()),
        index=df.index,
    )
    df["gap_s"] = (df["ts_to"] - df["ts"]).dt.total_seconds()
    if (df["gap_s"] < 0).any():
        raise AssertionError("negative interval gap")

    df["work_s"] = common.work_overlap_seconds(df["ts"], df["ts_to"], cfg)
    df["nonwork_s"] = df["gap_s"] - df["work_s"]
    if not np.allclose(df["work_s"] + df["nonwork_s"], df["gap_s"], atol=1e-6):
        raise AssertionError("work_s + nonwork_s != gap_s")

    out = df.rename(
        columns={
            "ts": "ts_from",
            "activity": "activity_from",
            "resource": "resource_from",
        }
    )
    out["is_system_from"] = out["resource_from"].isin(cfg["system_resources"])
    out["lifecycle_from"] = out["lifecycle"]
    out["wait_kind"] = common.classify_wait_kind(out, cfg)

    cols = [
        "case_id",
        "ts_from",
        "ts_to",
        "activity_from",
        "activity_to",
        "resource_from",
        "is_system_from",
        "gap_s",
        "work_s",
        "nonwork_s",
        "wait_kind",
    ]
    return out[cols].reset_index(drop=True)


# ---------------------------------------------------------------------------
# reporting
# ---------------------------------------------------------------------------
def print_instances(
    inst: pd.DataFrame, seg: pd.DataFrame, open_end: int, cfg: dict
) -> None:
    print(f"rows: {len(inst):,}; activities: {inst['activity'].nunique()}")
    print("\ninstances by activity:")
    print(inst.groupby("activity").size().sort_values(ascending=False).to_string())

    print(
        f"\nmedian instances per case: {float(inst.groupby('case_id').size().median()):.2f}"
    )
    wc_name = cfg["activities"]["w_complete_activity"]
    wc = inst[inst["activity"] == wc_name]
    print(
        f"{wc_name}: {len(wc):,} instances; median per case: {float(wc.groupby('case_id').size().median()):.2f}"
    )

    vc = inst["end_reason"].value_counts()
    print("\nend_reason:")
    print(pd.DataFrame({"n": vc, "share": (vc / len(inst)).round(4)}).to_string())

    closure = set(cfg["lifecycle"]["closure"])
    has_start = inst["n_segments"] > 0
    closed = inst["end_reason"].isin(closure)
    print("\nclosure buckets:")
    print(f"  started & closed:       {int((has_start & closed).sum()):,}")
    print(f"  started & not closed:   {int((has_start & ~closed).sum()):,}")
    print(f"  never started & closed: {int((~has_start & closed).sum()):,}")
    print(f"  never started & open:   {int((~has_start & ~closed).sum()):,}")
    never = ~has_start
    started_nc = has_start & ~closed
    print(f"  never started total:    {int(never.sum()):,} ({float(never.mean()):.4f})")
    print(
        f"  never started system-only share: {float(inst.loc[never, 'is_system_only'].mean()):.4f}"
    )
    print(f"  started & not closed share:      {float(started_nc.mean()):.6f}")

    print("\nper-activity medians (minutes):")
    per = inst.groupby("activity").agg(
        n=("instance_no", "size"),
        queue_p50=(
            "queue_s",
            lambda s: (
                float(s.dropna().median()) / 60.0 if s.notna().any() else float("nan")
            ),
        ),
        active_p50=("active_s", lambda s: float(s.median()) / 60.0),
        span_p50=("span_s", lambda s: float(s.median()) / 60.0),
    )
    print(per.round(1).to_string())

    print(
        f"\nsegments: {len(seg):,}; open-end segments: {open_end:,}; system segments: {int(seg['is_system'].sum()):,}"
    )


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main() -> None:
    cfg = common.load_config()
    common.ensure_dirs()

    print("=" * 78)
    print("02_silver: instances, segments, intervals")
    print("=" * 78)
    print("config:", common.CONFIG_PATH)

    events = common.read_events(cfg)
    print(f"events: {len(events):,} rows, {events['case_id'].nunique():,} cases")

    print("\n[case times]")
    cases = build_case_times(events, cfg)
    print(f"cases: {len(cases):,}; censored: {int(cases['censored'].sum()):,}")

    print("\n[instances + segments]")
    inst, seg, open_end = build_instances_and_segments(events, cfg)
    print_instances(inst, seg, open_end, cfg)

    w = events[events["origin"] == cfg["instances"]["source_origin"]]
    sched = w[w["lifecycle"] == cfg["lifecycle"]["schedule"]]
    print(
        f"\nschedule events by system: {float(sched['resource'].isin(cfg['system_resources']).mean()):.4f}"
    )

    # ---- asserts: instances / segments ----
    print("\n[asserts: instances / segments]")
    if (inst["t_end"] < inst["t_schedule"]).any():
        raise AssertionError("t_end < t_schedule")
    has_start = inst["t_first_start"].notna()
    if not (
        inst.loc[has_start, "t_schedule"] <= inst.loc[has_start, "t_first_start"]
    ).all():
        raise AssertionError("t_schedule > t_first_start")
    if not (inst.loc[has_start, "t_first_start"] <= inst.loc[has_start, "t_end"]).all():
        raise AssertionError("t_first_start > t_end")
    if (inst["active_s"] < 0).any():
        raise AssertionError("active_s < 0")
    if (inst["queue_s"].dropna() < 0).any():
        raise AssertionError("queue_s < 0")
    if (inst["active_s"] > inst["span_s"] + 1e-6).any():
        raise AssertionError("active_s > span_s")

    n_wf = int((events["origin"] == cfg["instances"]["source_origin"]).sum())
    if int(inst["n_events"].sum()) != n_wf:
        raise AssertionError("instance events do not cover all workflow events")
    if int(inst["n_segments"].sum()) != len(seg):
        raise AssertionError("n_segments mismatch")
    n_sched = int(
        (
            (events["origin"] == cfg["instances"]["source_origin"])
            & (events["lifecycle"] == cfg["lifecycle"]["schedule"])
        ).sum()
    )
    if len(inst) != n_sched:
        raise AssertionError("instance count != schedule count")
    if int(seg["is_system"].sum()) != 0:
        raise AssertionError("system resource has start/resume segments")

    wc_name = cfg["activities"]["w_complete_activity"]
    wc = inst[inst["activity"] == wc_name]
    if abs(float(wc.groupby("case_id").size().median()) - 1.0) > 1e-9:
        raise AssertionError("W_Complete median instances per case != 1")
    if (
        cfg["contract"].get("enforce", False)
        and len(wc) != cfg["contract"]["w_complete_schedule_events"]
    ):
        raise AssertionError("W_Complete instance count mismatch")

    case_active = inst.groupby("case_id")["active_s"].sum().rename("active_s")
    chk = cases.set_index("case_id").join(case_active, how="left")
    lead_total_s = (chk["t_last"] - chk["t0"]).dt.total_seconds()
    if not (chk["active_s"] <= lead_total_s + 1.0).all():
        raise AssertionError("case active_s > lead_total")

    seg_clip = seg.merge(cases, on="case_id", how="left", validate="many_to_one")
    t_end_clip = seg_clip["t_end"].copy()
    mask = (~seg_clip["censored"]) & (seg_clip["t_decision"] < t_end_clip)
    t_end_clip.loc[mask] = seg_clip.loc[mask, "t_decision"]
    seg_clip["active_clip_s"] = (
        (t_end_clip - seg_clip["t_start"]).dt.total_seconds().clip(lower=0)
    )
    case_active_sum = (
        seg_clip.groupby("case_id")["active_clip_s"].sum().rename("sum_clip_s")
    )
    case_active_union = common.union_active_seconds(seg, cases)
    cmp = pd.concat([case_active_sum, case_active_union], axis=1).fillna(0.0)
    cmp["excess_s"] = cmp["sum_clip_s"] - cmp["active_union_s"]

    chk2 = cases.set_index("case_id").join(case_active_union, how="left")
    chk2["active_union_s"] = chk2["active_union_s"].fillna(0.0)
    lead_dec_s = (chk2["t_decision"] - chk2["t0"]).dt.total_seconds()
    noncens = ~chk2["censored"]
    if not (chk2.loc[noncens, "active_union_s"] <= lead_dec_s[noncens] + 1.0).all():
        raise AssertionError("active union > lead_decision")
    print("  t_schedule <= t_first_start <= t_end: OK")
    print("  active_s >= 0, queue_s >= 0, active_s <= span_s: OK")
    print("  instance/schedule/segment counts: OK")
    print("  W_Complete median per case = 1: OK")
    print("  case active_s <= lead_total: OK")
    print("  active union <= lead_decision: OK")
    n_par = int((cmp["excess_s"] > 1.0).sum())
    print(
        f"  parallel-overlap cases (sum > union): {n_par:,}; "
        f"max excess: {cmp['excess_s'].max() / 3600:.2f} h"
    )
    fe_sum = cmp["sum_clip_s"] / lead_dec_s
    fe_union = cmp["active_union_s"] / lead_dec_s
    print(
        f"  flow_efficiency p50 sum={fe_sum[noncens].median():.6f}, "
        f"union={fe_union[noncens].median():.6f}"
    )

    # ---- intervals ----
    print("\n[intervals]")
    intervals = build_intervals(events, cases, cfg)
    print(f"rows: {len(intervals):,}")
    common.print_wait_kind_breakdown(intervals, cfg)
    print(f"work_s share: {intervals['work_s'].sum() / intervals['gap_s'].sum():.4f}")
    print(
        f"nonwork_s share: {intervals['nonwork_s'].sum() / intervals['gap_s'].sum():.4f}"
    )

    print("\n[asserts: intervals]")
    if not np.allclose(
        intervals["work_s"] + intervals["nonwork_s"], intervals["gap_s"], atol=1e-6
    ):
        raise AssertionError("work_s + nonwork_s != gap_s")

    sums = intervals.groupby("case_id")["gap_s"].sum().rename("interval_sum_s")
    chk3 = cases.set_index("case_id").join(sums, how="left")
    chk3["interval_sum_s"] = chk3["interval_sum_s"].fillna(0.0)
    noncens = ~chk3["censored"]
    lead_dec_s = (
        chk3.loc[noncens, "t_decision"] - chk3.loc[noncens, "t0"]
    ).dt.total_seconds()
    diff = (chk3.loc[noncens, "interval_sum_s"] - lead_dec_s).abs()
    if diff.max() > 1.0:
        raise AssertionError(
            f"interval sum != lead_decision (max diff {diff.max():.3f} s)"
        )

    cens = ~noncens
    if cens.any():
        lead_total_s = (
            chk3.loc[cens, "t_last"] - chk3.loc[cens, "t0"]
        ).dt.total_seconds()
        diff_c = (chk3.loc[cens, "interval_sum_s"] - lead_total_s).abs()
        if diff_c.max() > 1.0:
            raise AssertionError(
                f"interval sum != lead_total for censored (max diff {diff_c.max():.3f} s)"
            )
        print(f"  censored interval sum vs lead_total max diff: {diff_c.max():.3f} s")
    print(f"  interval sum vs lead_decision max diff: {diff.max():.3f} s")
    print("  work_s + nonwork_s == gap_s: OK")

    # ---- write ----
    print("\n[write]")
    for name, frame in [
        ("instances", inst),
        ("segments", seg),
        ("intervals", intervals),
    ]:
        path = common.SILVER / f"{name}.parquet"
        frame.to_parquet(path, index=False, compression="zstd")
        size_mb = path.stat().st_size / 1024 / 1024
        print(f"  {path.name}: {len(frame):,} rows, {size_mb:.2f} MB")

    print("\nDONE 02_silver")


if __name__ == "__main__":
    main()
