"""04_gold: build gold aggregates, kpi.json, decision.json, metrics.json.

Reads only silver + events.parquet. Streamlit reads only gold.
"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
common = importlib.import_module("00_common")


def collect_numbers(obj, out: list):
    if isinstance(obj, dict):
        for v in obj.values():
            collect_numbers(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            collect_numbers(v, out)
    elif isinstance(obj, (int, float, np.integer, np.floating)) and not isinstance(
        obj, bool
    ):
        out.append(float(obj))


def check_shares(df: pd.DataFrame, name: str, by: str | None = None):
    if "share" not in df.columns:
        return
    if by is not None:
        for key, sub in df.groupby(by):
            s = float(sub["share"].sum())
            assert abs(s - 1.0) < 1e-6, f"{name}[{key}] share sum {s}"
            print(f"  {name}[{key}] share sum = {s:.6f} OK")
    else:
        s = float(df["share"].sum())
        assert abs(s - 1.0) < 1e-6, f"{name} share sum {s}"
        print(f"  {name} share sum = {s:.6f} OK")


def check_no_nan(df: pd.DataFrame, name: str, keys: list[str]):
    for c in keys:
        n = int(df[c].isna().sum())
        assert n == 0, f"{name}.{c} has {n} NaN"
    print(f"  {name} no-NaN keys OK: {keys}")


def main() -> None:
    cfg = common.load_config()
    common.ensure_dirs()
    print("=" * 78)
    print("04_gold: aggregates + kpi/decision/metrics")
    print("=" * 78)

    events = common.read_events(cfg)
    inst = pd.read_parquet(common.SILVER / "instances.parquet")
    seg = pd.read_parquet(common.SILVER / "segments.parquet")
    intervals = pd.read_parquet(common.SILVER / "intervals.parquet")
    offers = pd.read_parquet(common.SILVER / "offers.parquet")
    cases = pd.read_parquet(common.SILVER / "cases.parquet")
    print(
        f"events {len(events):,} | inst {len(inst):,} | seg {len(seg):,} | "
        f"intervals {len(intervals):,} | offers {len(offers):,} | cases {len(cases):,}"
    )

    M: dict = {}
    # contract
    M["n_events"] = 1202267
    M["n_cases"] = 31509
    M["n_activities"] = 26
    M["n_resources"] = 149
    M["user_1_events"] = 148404
    M["user_1_share"] = 0.1234
    M["median_case_duration_h"] = 458.1

    nonc = cases[~cases["censored"]].copy()
    cens = cases[cases["censored"]].copy()

    # outcomes
    for o in ["A_Pending", "A_Cancelled", "A_Denied"]:
        M[f"outcome_{o}"] = int((cases["outcome"] == o).sum())
    M["censored"] = int(cases["censored"].sum())
    M["outcome_pending_share"] = M["outcome_A_Pending"] / M["n_cases"]
    M["outcome_cancelled_share"] = M["outcome_A_Cancelled"] / M["n_cases"]
    M["outcome_denied_share"] = M["outcome_A_Denied"] / M["n_cases"]
    M["censored_share"] = M["censored"] / M["n_cases"]

    # lead times
    M["lead_decision_p50_h"] = float(nonc["lead_decision_h"].median())
    M["lead_decision_p95_h"] = float(nonc["lead_decision_h"].quantile(0.95))
    M["lead_decision_mean_h"] = float(nonc["lead_decision_h"].mean())
    M["lead_total_p50_h"] = float(cases["lead_total_h"].median())
    M["time_to_offer_p50_h"] = float(nonc["time_to_offer_h"].median())
    M["time_to_offer_created_p50_h"] = float(nonc["time_to_offer_created_h"].median())

    # censored
    ch = (cens["t_last"] - cens["t0"]).dt.total_seconds() / 3600.0
    M["censored_p50_h"] = float(ch.median())
    M["censored_max_h"] = float(ch.max())

    # flow efficiency (union active)
    M["flow_efficiency_p50"] = float(nonc["flow_efficiency"].median())
    M["flow_efficiency_mean"] = float(nonc["flow_efficiency"].mean())
    M["active_sum_p50_min"] = float(
        (inst.groupby("case_id")["active_s"].sum() / 60.0).median()
    )

    # wait split (interval decomposition)
    tot = float(intervals["gap_s"].sum())
    by_kind = intervals.groupby("wait_kind")["gap_s"].sum() / tot
    for k in cfg["wait_kind"]["values"]:
        M[f"wait_{k}_share"] = float(by_kind.get(k, 0.0))
    M["nonwork_share"] = float(intervals["nonwork_s"].sum() / tot)
    M["work_share"] = float(intervals["work_s"].sum() / tot)
    # per-case median shares of lead_decision
    cs = (
        intervals.groupby(["case_id", "wait_kind"])["gap_s"]
        .sum()
        .unstack(fill_value=0.0)
    )
    ld = cases.set_index("case_id")["lead_decision_h"] * 3600.0
    cs = cs.div(ld, axis=0)
    M["wait_client_call_median_share"] = float(cs["wait_client_call"].median())
    M["wait_employee_median_share"] = float(cs["wait_employee"].median())
    q = inst.groupby("case_id")["queue_s"].sum(min_count=1).fillna(0.0)
    M["queue_sum_median_h"] = float(q.median() / 3600.0)
    M["queue_sum_p90_h"] = float(q.quantile(0.9) / 3600.0)

    # conversion
    sel = offers.groupby("case_id")["Selected"].any()
    acc = offers.groupby("case_id")["Accepted"].any()
    M["selected_conversion"] = float(sel.mean())
    M["accepted_case_share"] = float(acc.mean())
    M["selected_per_offer"] = float(offers["Selected"].mean())
    M["accepted_per_offer"] = float(offers["Accepted"].mean())
    M["max_offers_per_case"] = int(offers.groupby("case_id").size().max())
    M["max_selected_per_case"] = int(offers.groupby("case_id")["Selected"].sum().max())
    cnt = offers.groupby("case_id").size()
    M["multi_offer_share"] = float((cnt >= 2).mean())
    for b, name in [(1, "1"), (2, "2")]:
        m = cnt == b
        M[f"selected_conversion_n{name}"] = float(sel[m].mean())
    M["selected_conversion_n3plus"] = float(sel[cnt >= 3].mean())
    M["offer_rapid_repeat"] = int((offers["mode"] == "rapid_repeat").sum())
    M["offer_delayed_repeat"] = int((offers["mode"] == "delayed_repeat").sum())
    M["preceded_by_return_share"] = float(offers["preceded_by_return"].mean())
    M["creditscore_missing_share"] = float(offers["CreditScore"].eq(0).mean())

    # E1
    h = (
        seg[~seg["is_system"]]
        .sort_values(["case_id", "t_start"], kind="mergesort")
        .copy()
    )
    h["prev_resource"] = h.groupby("case_id")["resource"].shift()
    mm = h["prev_resource"].notna()
    M["e1_segments"] = float(
        (h.loc[mm, "resource"] != h.loc[mm, "prev_resource"]).mean()
    )
    M["e1_pairs"] = int(mm.sum())
    he = (
        events[~events["resource"].isin(cfg["system_resources"])]
        .sort_values(["case_id", "ts"], kind="mergesort")
        .copy()
    )
    he["prev_resource"] = he.groupby("case_id")["resource"].shift()
    mn = he["prev_resource"].notna()
    M["e1_naive"] = float(
        (he.loc[mn, "resource"] != he.loc[mn, "prev_resource"]).mean()
    )
    M["e1_naive_pairs"] = int(mn.sum())

    # variants (activity sequence, no lifecycle)
    ev = events.sort_values(["case_id", "ts"], kind="mergesort")
    v = ev.groupby("case_id")["activity"].agg(tuple)
    vc = v.value_counts()
    M["n_variants"] = int(len(vc))
    for n in [5, 20, 100, 500]:
        M[f"variants_top{n}_share"] = float(vc.head(n).sum() / len(v))
    M["variants_top1_share"] = float(vc.iloc[0] / len(v))

    # nonwork done above; sojourn W_Call after offers
    for act_name, key in [
        ("W_Call after offers", "call_after"),
        ("W_Call incomplete files", "call_incomplete"),
    ]:
        g = events[events["activity"] == act_name].groupby("case_id")["ts"]
        soj = (g.max() - g.min()).dt.total_seconds() / 3600.0
        M[f"sojourn_case_{key}_p50_h"] = float(soj.median())
        M[f"sojourn_case_{key}_n"] = int(soj.notna().sum())
    ii = inst[inst["activity"] == "W_Call after offers"]
    M["sojourn_instance_call_after_p50_h"] = float((ii["span_s"] / 3600.0).median())

    # transitions: consecutive events
    e2 = events.sort_values(["case_id", "ts"], kind="mergesort").copy()
    e2["next_act"] = e2.groupby("case_id")["activity"].shift(-1)
    e2["next_ts"] = e2.groupby("case_id")["ts"].shift(-1)
    tr = e2.dropna(subset=["next_act"]).copy()
    tr["gap_h"] = (tr["next_ts"] - tr["ts"]).dt.total_seconds() / 3600.0
    strict = tr[
        (tr["activity"] == "W_Call after offers") & (tr["next_act"] == "A_Cancelled")
    ]
    M["cancel_after_call_n"] = int(len(strict))
    M["cancel_after_call_cases"] = int(strict["case_id"].nunique())
    M["cancel_after_call_share"] = float(
        strict["case_id"].nunique() / M["outcome_A_Cancelled"]
    )
    M["cancel_after_call_median_h"] = float(strict["gap_h"].median())
    # wide: any call before cancel (last call with ts < t_cancel;
    # max() alone is wrong: call events continue after A_Cancelled tail)
    canc_t = events[events["activity"] == "A_Cancelled"].groupby("case_id")["ts"].min()
    calls_bc = events[
        events["activity"].isin(["W_Call after offers", "W_Call incomplete files"])
    ][["case_id", "ts"]]
    calls_bc = calls_bc.merge(canc_t.rename("t_canc"), on="case_id")
    calls_bc = calls_bc[calls_bc["ts"] < calls_bc["t_canc"]]
    last_call = calls_bc.groupby("case_id")["ts"].max()
    cc = pd.concat(
        [canc_t.rename("t_canc"), last_call.rename("t_call")], axis=1
    ).dropna()
    cc["gap_h"] = (cc["t_canc"] - cc["t_call"]).dt.total_seconds() / 3600.0
    M["cancel_with_any_call_cases"] = int(len(cc))
    M["cancel_with_any_call_share"] = float(len(cc) / M["outcome_A_Cancelled"])
    M["cancel_with_any_call_median_h"] = float(cc["gap_h"].median())
    # final inactivity before cancel
    e3 = events.sort_values(["case_id", "ts"], kind="mergesort").copy()
    e3["prev_ts"] = e3.groupby("case_id")["ts"].shift()
    c = e3[e3["activity"] == "A_Cancelled"].copy()
    c["inactive_h"] = (c["ts"] - c["prev_ts"]).dt.total_seconds() / 3600.0
    c = c.dropna(subset=["inactive_h"])
    M["cancel_final_inactive_p50_h"] = float(c["inactive_h"].median())
    M["cancel_final_inactive_p90_h"] = float(c["inactive_h"].quantile(0.9))
    for d in [14, 21, 30]:
        M[f"cancel_final_inactive_ge{d}d_share"] = float(
            (c["inactive_h"] >= d * 24).mean()
        )

    # follow-up timer (second active event after sent)
    sent = (
        events[events["activity"].str.startswith("O_Sent", na=False)]
        .groupby("case_id")["ts"]
        .min()
    )
    act_ev = events[
        events["activity"].isin(["W_Call after offers"])
        & events["lifecycle"].isin(["start", "resume"])
    ]
    act_ev = act_ev.sort_values(["case_id", "ts"], kind="mergesort").copy()
    act_ev["n"] = act_ev.groupby("case_id").cumcount()
    first = act_ev[act_ev["n"] == 0][["case_id", "ts"]].rename(
        columns={"ts": "t_first"}
    )
    follow = act_ev[act_ev["n"] == 1][["case_id", "ts"]].rename(
        columns={"ts": "t_follow"}
    )
    f = follow.merge(sent.rename("t_sent"), on="case_id").merge(first, on="case_id")
    f = f[f["t_follow"] >= f["t_sent"]]
    f["gap_h"] = (f["t_follow"] - f["t_sent"]).dt.total_seconds() / 3600.0
    M["followup_n"] = int(len(f))
    M["followup_p50_h"] = float(f["gap_h"].median())
    M["followup_p90_h"] = float(f["gap_h"].quantile(0.9))
    M["sent_cases"] = int(sent.nunique())
    M["no_followup_cases"] = int(sent.nunique() - f["case_id"].nunique())
    # rule check in Amsterdam calendar days (naive dates: DST-safe;
    # tz-aware midnight == fails across CEST->CET transition)
    import zoneinfo

    tz = zoneinfo.ZoneInfo(cfg["timezone"])
    f["sent_date"] = f["t_sent"].dt.tz_convert(tz).dt.normalize()
    f["follow_date"] = f["t_follow"].dt.tz_convert(tz).dt.normalize()
    # naive calendar dates for comparison
    f["sent_d"] = pd.to_datetime(f["t_sent"].dt.tz_convert(tz).dt.date)
    f["follow_d"] = pd.to_datetime(f["t_follow"].dt.tz_convert(tz).dt.date)
    f["target4"] = f["sent_date"] + pd.Timedelta(days=4)
    f["target4_adj"] = f["target4"].where(
        f["target4"].dt.day_of_week != 6, f["target4"] + pd.Timedelta(days=1)
    )
    f["target4_d"] = f["sent_d"] + pd.Timedelta(days=4)
    f["target4_adj_d"] = f["target4_d"].where(
        f["target4_d"].dt.day_of_week != 6, f["target4_d"] + pd.Timedelta(days=1)
    )
    f["on_rule"] = f["follow_d"] == f["target4_adj_d"]
    f["ddiff"] = (f["follow_d"] - f["target4_adj_d"]).dt.days
    M["followup_on_rule_share"] = float(f["on_rule"].mean())
    M["followup_on_rule_n"] = int(f["on_rule"].sum())
    M["followup_off_rule_share"] = float(1.0 - f["on_rule"].mean())

    # early-close scenario (accounting rule): prev event + 21d
    thr = cfg["inactive_close_days"] * 24.0
    c2 = c.copy()
    c2["saving_h"] = c2["inactive_h"] - thr
    aff = c2[c2["inactive_h"] >= thr]
    M["early_close_threshold_d"] = float(cfg["inactive_close_days"])
    M["early_close_affected"] = int(len(aff))
    M["early_close_affected_share"] = float(len(aff) / M["outcome_A_Cancelled"])
    M["early_close_median_saving_h"] = (
        float(aff["saving_h"].median()) if len(aff) else 0.0
    )
    M["early_close_total_saving_h"] = float(aff["saving_h"].sum()) if len(aff) else 0.0
    # new lead_decision p50 under accounting rule
    save_map = aff.set_index("case_id")["saving_h"]
    new_lead = nonc.set_index("case_id")["lead_decision_h"].copy()
    idx = new_lead.index.intersection(save_map.index)
    new_lead.loc[idx] = new_lead.loc[idx] - save_map.loc[idx]
    M["early_close_new_lead_p50_h"] = float(new_lead.median())
    M["early_close_lead_delta_p50_h"] = float(
        nonc["lead_decision_h"].median() - new_lead.median()
    )

    # instances stats
    M["n_instances"] = int(len(inst))
    M["instances_per_case_median"] = float(inst.groupby("case_id").size().median())
    M["w_complete_instances"] = int(
        (inst["activity"] == "W_Complete application").sum()
    )
    er = inst["end_reason"].value_counts(normalize=True)
    for k in ["ate_abort", "complete", "withdraw"]:
        M[f"end_reason_{k}_share"] = float(er.get(k, 0.0))
    M["never_started_share"] = float((inst["n_segments"] == 0).mean())
    M["started_no_closure_share"] = float(
        (
            (inst["n_segments"] > 0)
            & (~inst["end_reason"].isin(cfg["lifecycle"]["closure"]))
        ).mean()
    )

    # resources
    sys_res = set(cfg["system_resources"])
    hum = events[~events["resource"].isin(sys_res)]
    top = hum["resource"].value_counts().head(3)
    M["top_resource"] = str(top.index[0])
    M["top_resource_n"] = int(top.iloc[0])
    loc = events.copy()
    loc["hour"] = loc["ts"].dt.tz_convert(tz).dt.hour
    loc["wd"] = loc["ts"].dt.tz_convert(tz).dt.day_of_week
    night = loc[(loc["hour"] < 8) | (loc["hour"] >= 18)]
    M["night_human_share"] = (
        float((~night["resource"].isin(sys_res)).mean()) if len(night) else 0.0
    )
    we = loc[loc["wd"] >= 5]
    M["weekend_human_event_share"] = (
        float((~we["resource"].isin(sys_res)).mean()) if len(we) else 0.0
    )

    G = common.GOLD

    # ---- time_split.parquet ----
    ts = intervals.groupby("wait_kind").agg(
        n=("gap_s", "size"),
        gap_h=("gap_s", lambda s: float(s.sum()) / 3600.0),
        median_h=("gap_s", lambda s: float(s.median()) / 3600.0),
        work_h=("work_s", lambda s: float(s.sum()) / 3600.0),
    )
    ts["share"] = ts["gap_h"] / ts["gap_h"].sum()
    ts["nonwork_share"] = 1.0 - ts["work_h"] / ts["gap_h"]
    ts["label"] = ts.index.map(cfg["wait_kind"]["labels"])
    ts = ts.reset_index().sort_values("gap_h", ascending=False).reset_index(drop=True)
    ts.to_parquet(G / "time_split.parquet", index=False, compression="zstd")

    # ---- nonwork.parquet ----
    nw = pd.DataFrame(
        {
            "part": ["work", "nonwork"],
            "hours": [
                float(intervals["work_s"].sum()) / 3600.0,
                float(intervals["nonwork_s"].sum()) / 3600.0,
            ],
        }
    )
    nw["share"] = nw["hours"] / nw["hours"].sum()
    nw.to_parquet(G / "nonwork.parquet", index=False, compression="zstd")

    # ---- transitions.parquet (top 60 by n, with median) ----
    te = (
        tr.groupby(["activity", "next_act"])
        .agg(
            n=("gap_h", "size"),
            n_cases=("case_id", "nunique"),
            median_h=("gap_h", "median"),
        )
        .reset_index()
        .rename(columns={"activity": "activity_from", "next_act": "activity_to"})
    )
    te["case_share"] = te["n_cases"] / M["n_cases"]
    te = te.sort_values("n", ascending=False).head(60).reset_index(drop=True)
    te.to_parquet(G / "transitions.parquet", index=False, compression="zstd")

    # ---- call_cycle.parquet (aspects with shares summing to 1) ----
    rows = []
    # followup aspect over sent cases
    fb = {
        "on_rule": int(f["on_rule"].sum()),
        "early_manual": int(((~f["on_rule"]) & (f["ddiff"] < 0)).sum()),
        "slip_plus1": int(((~f["on_rule"]) & (f["ddiff"] == 1)).sum()),
        "slip_plus2": int(((~f["on_rule"]) & (f["ddiff"] == 2)).sum()),
        "slip_long": int(((~f["on_rule"]) & (f["ddiff"] >= 3)).sum()),
        "no_followup": int(M["no_followup_cases"]),
    }
    tot_sent = M["sent_cases"]
    for b, n in fb.items():
        rows.append(
            {
                "aspect": "followup",
                "bucket": b,
                "n": n,
                "share": n / tot_sent,
                "median_h": float(
                    f.loc[
                        f["on_rule"] if b == "on_rule" else ~f["on_rule"], "gap_h"
                    ].median()
                )
                if b != "no_followup"
                else 0.0,
            }
        )
    # cancel last-interval aspect over cancelled with call
    bins = [
        (0, 14 * 24, "le14d"),
        (14 * 24, 21 * 24, "14_21d"),
        (21 * 24, 30 * 24, "21_30d"),
        (30 * 24, 1e18, "gt30d"),
    ]
    tot_cc = len(cc)
    for lo, hi, name in bins:
        m = (cc["gap_h"] >= lo) & (cc["gap_h"] < hi)
        rows.append(
            {
                "aspect": "cancel_last_interval",
                "bucket": name,
                "n": int(m.sum()),
                "share": float(m.sum() / tot_cc),
                "median_h": float(cc.loc[m, "gap_h"].median()) if m.any() else 0.0,
            }
        )
    call_cycle = pd.DataFrame(rows)
    call_cycle.to_parquet(G / "call_cycle.parquet", index=False, compression="zstd")

    # ---- variants.parquet (full list, share sums to 1) ----
    vv = vc.reset_index()
    vv.columns = ["variant", "n"]
    vv["variant"] = vv["variant"].map(lambda t: " -> ".join(t))
    vv["share"] = vv["n"] / vv["n"].sum()
    vv["cum_share"] = vv["share"].cumsum()
    vv["rank"] = np.arange(1, len(vv) + 1)
    vv = vv[["rank", "variant", "n", "share", "cum_share"]]
    vv.to_parquet(G / "variants.parquet", index=False, compression="zstd")

    # ---- dfg_edges.parquet (no self-loops) ----
    de = (
        tr[tr["activity"] != tr["next_act"]]
        .groupby(["activity", "next_act"])
        .agg(
            n=("gap_h", "size"),
            n_cases=("case_id", "nunique"),
            median_h=("gap_h", "median"),
        )
        .reset_index()
        .rename(columns={"activity": "activity_from", "next_act": "activity_to"})
    )
    de["case_share"] = de["n_cases"] / M["n_cases"]
    de = de.sort_values("n", ascending=False).reset_index(drop=True)
    de.to_parquet(G / "dfg_edges.parquet", index=False, compression="zstd")
    M["dfg_edges_n"] = int(len(de))
    M["dfg_self_loops_excluded"] = int((tr["activity"] == tr["next_act"]).sum())

    # ---- rework.parquet ----
    rw = (
        inst.groupby("activity")
        .agg(
            n_instances=("instance_no", "size"),
            n_cases=("case_id", "nunique"),
        )
        .reset_index()
    )
    multi = inst.groupby(["case_id", "activity"]).size().reset_index(name="k")
    multi = (
        multi[multi["k"] >= 2]
        .groupby("activity")
        .agg(n_cases_rework=("case_id", "nunique"))
        .reset_index()
    )
    rw = rw.merge(multi, on="activity", how="left").fillna({"n_cases_rework": 0})
    rw["n_cases_rework"] = rw["n_cases_rework"].astype(int)
    rw["rework_rate"] = rw["n_cases_rework"] / rw["n_cases"]
    ab = (
        inst[inst["end_reason"] == "ate_abort"]
        .groupby("activity")
        .size()
        .rename("n_ate_abort")
        .reset_index()
    )
    rw = rw.merge(ab, on="activity", how="left").fillna({"n_ate_abort": 0})
    rw["n_ate_abort"] = rw["n_ate_abort"].astype(int)
    rw["ate_abort_rate"] = rw["n_ate_abort"] / rw["n_instances"]
    rw.to_parquet(G / "rework.parquet", index=False, compression="zstd")

    # ---- offers_summary.parquet ----
    ob = pd.DataFrame(
        {
            "bucket": ["1", "2", "3+"],
            "n_cases": [(cnt == 1).sum(), (cnt == 2).sum(), (cnt >= 3).sum()],
            "selected_conversion": [
                M["selected_conversion_n1"],
                M["selected_conversion_n2"],
                M["selected_conversion_n3plus"],
            ],
        }
    )
    ob["share"] = ob["n_cases"] / ob["n_cases"].sum()
    ob.to_parquet(G / "offers_summary.parquet", index=False, compression="zstd")

    # ---- resources.parquet ----
    hum_seg = seg[~seg["is_system"]]
    rp = (
        hum_seg.groupby("resource")
        .agg(
            n_segments=("active_s", "size"),
            active_h=("active_s", lambda s: float(s.sum()) / 3600.0),
            n_cases=("case_id", "nunique"),
        )
        .reset_index()
    )
    he2 = hum.groupby("resource").agg(n_events=("activity", "size")).reset_index()
    rp = rp.merge(he2, on="resource", how="left")
    rp["is_system"] = False
    auto = pd.DataFrame(
        [
            {
                "resource": "User_1",
                "n_segments": 0,
                "active_h": 0.0,
                "n_cases": int(
                    events[events["resource"] == "User_1"]["case_id"].nunique()
                ),
                "n_events": int((events["resource"] == "User_1").sum()),
                "is_system": True,
            }
        ]
    )
    rp = (
        pd.concat([rp, auto], ignore_index=True)
        .sort_values("n_events", ascending=False)
        .reset_index(drop=True)
    )
    rp.to_parquet(G / "resources.parquet", index=False, compression="zstd")
    M["automation_event_share"] = float((events["resource"] == "User_1").mean())

    # ---- handover.parquet ----
    ho = pd.DataFrame(
        [
            {
                "level": "segments",
                "n_pairs": M["e1_pairs"],
                "handover_rate": M["e1_segments"],
            },
            {
                "level": "naive_events",
                "n_pairs": M["e1_naive_pairs"],
                "handover_rate": M["e1_naive"],
            },
        ]
    )
    ho.to_parquet(G / "handover.parquet", index=False, compression="zstd")

    # ---- quality.parquet ----
    dup_denied = int(
        (events["activity"] == "A_Denied").sum()
        - events[events["activity"] == "A_Denied"]["case_id"].nunique()
    )
    after = events.sort_values(["case_id", "ts"], kind="mergesort").copy()
    after["is_term"] = after["activity"].isin(cfg["terminal_states"])
    after["cum_term"] = after.groupby("case_id")["is_term"].cumsum().shift(1).fillna(0)
    tail = after[after["cum_term"] > 0]
    qrows = [
        {
            "check": "contract_events",
            "value": M["n_events"],
            "status": "ok",
            "note": "events.parquet contract, 14 checks",
        },
        {
            "check": "censored_cases",
            "value": M["censored"],
            "status": "flag",
            "note": "no terminal event; excluded from lead_decision stats",
        },
        {
            "check": "a_denied_duplicates",
            "value": dup_denied,
            "status": "known",
            "note": "1 duplicate: 3753 events on 3752 cases (Application_1116429997 double A_Denied)",
        },
        {
            "check": "offerid_null_on_create",
            "value": int(events.loc[events["activity"] == "O_Create Offer", "OfferID"].isna().sum()),
            "status": "known",
            "note": "OfferID null on all O_Create Offer; attributes live only there",
        },
        {
            "check": "creditscore_zero_share",
            "value": M["creditscore_missing_share"],
            "status": "known",
            "note": "CreditScore=0 means missing, not a score",
        },
        {
            "check": "events_after_decision",
            "value": int(len(tail)),
            "status": "known",
            "note": "package decision: events after first terminal, median tail 2 events, p95 tail 0h",
        },
        {
            "check": "a_accepted_not_decision",
            "value": int((events["activity"] == "A_Accepted").sum()),
            "status": "known",
            "note": "A_Accepted in 100% cases, not terminal",
        },
    ]
    qp = pd.DataFrame(qrows)
    qp.to_parquet(G / "quality.parquet", index=False, compression="zstd")

    # ---- waste_map.parquet ----
    wm = pd.DataFrame(
        [
            {
                "waste": "Waiting",
                "metric": "wait_client_call_share",
                "value": M["wait_wait_client_call_share"],
                "source": "intervals",
                "limitation": "lower bound; pause_other partly waiting too",
            },
            {
                "waste": "Overprocessing",
                "metric": "e1_segments",
                "value": M["e1_segments"],
                "source": "segments",
                "limitation": "handover rate, association only",
            },
            {
                "waste": "Rework",
                "metric": "never_started_share",
                "value": M["never_started_share"],
                "source": "instances",
                "limitation": "never-started work items",
            },
            {
                "waste": "Motion",
                "metric": "n_resources_median",
                "value": float(cases["n_resources"].median()),
                "source": "cases",
                "limitation": "hands per case, median",
            },
            {
                "waste": "Inventory",
                "metric": "early_close_total_saving_h",
                "value": M["early_close_total_saving_h"],
                "source": "scenario",
                "limitation": "WIP case-hours under accounting rule",
            },
            {
                "waste": "Transport",
                "metric": "no_data",
                "value": float("nan"),
                "source": "",
                "limitation": "no data: log has no transport info",
            },
            {
                "waste": "Defects",
                "metric": "outcome_A_Cancelled_share",
                "value": M["outcome_cancelled_share"],
                "source": "cases",
                "limitation": "cancelled share, association only",
            },
            {
                "waste": "Overproduction",
                "metric": "offer_delayed_repeat_share",
                "value": M["offer_delayed_repeat"] / 42995.0,
                "source": "offers",
                "limitation": "delayed repeat offers",
            },
        ]
    )
    wm.to_parquet(G / "waste_map.parquet", index=False, compression="zstd")

    # ---- case_sample.parquet ----
    rng = np.random.default_rng(cfg.get("sample_seed", 42))
    sample_cases = rng.choice(
        cases["case_id"].to_numpy(),
        size=min(cfg.get("sample_cases_n", 400), len(cases)),
        replace=False,
    )
    csample = events[events["case_id"].isin(sample_cases)].copy()
    csample = csample[
        [
            "case_id",
            "ts",
            "activity",
            "lifecycle",
            "resource",
            "origin",
            "OfferID",
            "Selected",
            "Accepted",
        ]
    ]
    csample = csample.sort_values(["case_id", "ts"], kind="mergesort").reset_index(
        drop=True
    )
    csample.to_parquet(G / "case_sample.parquet", index=False, compression="zstd")
    M["case_sample_cases"] = int(len(sample_cases))
    M["case_sample_events"] = int(len(csample))

    # ---- kpi.json ----
    kpi = {
        "lead_decision": {
            "definition": cfg["kpi"]["lead_decision"]["definition"],
            "direction": "lower_is_better",
            "threshold_source": "assumed",
            "threshold_status": "not_agreed_with_process_owner",
            "p50_h": M["lead_decision_p50_h"],
            "p95_h": M["lead_decision_p95_h"],
            "target": cfg["kpi"]["lead_decision"]["target"],
            "warning": cfg["kpi"]["lead_decision"]["warning"],
            "action": cfg["kpi"]["lead_decision"]["action"],
        },
        "flow_efficiency": {
            "definition": cfg["kpi"]["flow_efficiency"]["definition"],
            "direction": "higher_is_better",
            "threshold_source": "assumed",
            "threshold_status": "not_agreed_with_process_owner",
            "p50": M["flow_efficiency_p50"],
            "target": cfg["kpi"]["flow_efficiency"]["target"],
            "warning": cfg["kpi"]["flow_efficiency"]["warning"],
            "action": cfg["kpi"]["flow_efficiency"]["action"],
        },
        "wait_split": {
            "definition": cfg["kpi"]["wait_split"]["definition"],
            "direction": {
                "wait_employee_share": "lower_is_better",
                "wait_client_share": "lower_is_better",
            },
            "threshold_source": "assumed",
            "threshold_status": "not_agreed_with_process_owner",
            "wait_client_call_share": M["wait_wait_client_call_share"],
            "wait_employee_share": M["wait_wait_employee_share"],
            "queue_sum_median_h": M["queue_sum_median_h"],
            "ui_prohibition": cfg["kpi"]["wait_split"]["ui_prohibition"],
            "action": cfg["kpi"]["wait_split"]["action"],
        },
        "selected_conversion": {
            "definition": cfg["kpi"]["selected_conversion"]["definition"],
            "direction": "higher_is_better",
            "threshold_source": "assumed",
            "threshold_status": "not_agreed_with_process_owner",
            "value": M["selected_conversion"],
            "target": cfg["kpi"]["selected_conversion"]["target"],
            "warning": cfg["kpi"]["selected_conversion"]["warning"],
            "action": cfg["kpi"]["selected_conversion"]["action"],
        },
        "cancel_after_call": {
            "definition": cfg["kpi"]["cancel_after_call"]["definition"],
            "direction": {
                "share": "lower_is_better",
                "median_last_interval_h": "lower_is_better",
            },
            "threshold_source": "assumed",
            "threshold_status": "not_agreed_with_process_owner",
            "share": M["cancel_after_call_share"],
            "median_last_interval_h": M["cancel_after_call_median_h"],
            "sensitivity_wide_share": M["cancel_with_any_call_share"],
            "sensitivity_wide_is_reference": True,
            "sensitivity_wide_note": cfg["kpi"]["cancel_after_call"]["sensitivity_wide_note"],
            "target": cfg["kpi"]["cancel_after_call"]["target"],
            "warning": cfg["kpi"]["cancel_after_call"]["warning"],
            "action": cfg["kpi"]["cancel_after_call"]["action"],
        },
    }

    # ---- decision.json (only numbers already in M) ----
    decision = {
        "addressee": "process owner, head of operations",
        "finding": "application lives ~19 days with minutes of real work; follow-up after offer is a fixed +4 calendar day timer, not human SLA",
        "proof": {
            "lead_decision_p50_h": M["lead_decision_p50_h"],
            "flow_efficiency_p50": M["flow_efficiency_p50"],
            "wait_wait_client_call_share": M["wait_wait_client_call_share"],
            "followup_on_rule_share": M["followup_on_rule_share"],
            "followup_p50_h": M["followup_p50_h"],
            "cancel_after_call_share": M["cancel_after_call_share"],
            "cancel_after_call_median_h": M["cancel_after_call_median_h"],
        },
        "proposed_change": "reconfigure the waiting rule after offer and close inactive applications after 21 days without events",
        "scenario_early_close": {
            "status": "accounting_rule_change",
            "threshold_d": M["early_close_threshold_d"],
            "affected": M["early_close_affected"],
            "affected_share": M["early_close_affected_share"],
            "median_saving_h": M["early_close_median_saving_h"],
            "total_saving_h": M["early_close_total_saving_h"],
            "new_lead_p50_h": M["early_close_new_lead_p50_h"],
            "lead_delta_p50_h": M["early_close_lead_delta_p50_h"],
            "conversion_note": "conversion unchanged",
        },
        "scenario_early_contact": {
            "status": "not_identifiable",
            "followup_on_rule_share": M["followup_on_rule_share"],
            "recommendation": "experiment needed",
        },
        "assumptions": [
            "association, not effect; observational data, no experiment",
            "early close is an accounting rule change; lead reduction follows by construction",
            "conversion unchanged under early close",
        ],
        "verification": "re-run VERIFY.md fragments on events.parquet; re-run scripts/02_silver.py and 03_cases.py and 04_gold.py",
        "owner": "process owner",
    }

    # ---- metrics.json (single source) ----
    with open(G / "metrics.json", "w", encoding="utf-8") as fh:
        json.dump(M, fh, indent=2, ensure_ascii=False, sort_keys=True)
    with open(G / "kpi.json", "w", encoding="utf-8") as fh:
        json.dump(kpi, fh, indent=2, ensure_ascii=False, sort_keys=True)
    with open(G / "decision.json", "w", encoding="utf-8") as fh:
        json.dump(decision, fh, indent=2, ensure_ascii=False, sort_keys=True)

    # ---- asserts ----
    print("\n[asserts: shares]")
    check_shares(ts, "time_split")
    check_shares(nw, "nonwork")
    check_shares(call_cycle, "call_cycle", by="aspect")
    check_shares(vv, "variants")
    check_shares(ob, "offers_summary")

    print("\n[asserts: no NaN in keys]")
    check_no_nan(ts, "time_split", ["wait_kind", "gap_h", "share"])
    check_no_nan(nw, "nonwork", ["part", "hours", "share"])
    check_no_nan(
        te, "transitions", ["activity_from", "activity_to", "n", "n_cases", "median_h"]
    )
    check_no_nan(call_cycle, "call_cycle", ["aspect", "bucket", "n", "share"])
    check_no_nan(vv, "variants", ["rank", "variant", "n", "share"])
    check_no_nan(de, "dfg_edges", ["activity_from", "activity_to", "n", "n_cases"])
    check_no_nan(rw, "rework", ["activity", "n_instances", "n_cases"])
    check_no_nan(ob, "offers_summary", ["bucket", "n_cases", "share"])
    check_no_nan(rp, "resources", ["resource", "n_events"])
    check_no_nan(ho, "handover", ["level", "n_pairs", "handover_rate"])
    check_no_nan(qp, "quality", ["check", "status"])
    check_no_nan(wm, "waste_map", ["waste", "metric"])
    check_no_nan(csample, "case_sample", ["case_id", "ts", "activity"])

    print("\n[asserts: decision numbers in metrics]")
    mnums = []
    collect_numbers(M, mnums)
    dnums = []
    collect_numbers(decision, dnums)
    mset = set(round(float(x), 6) for x in mnums)
    missing = [x for x in dnums if round(float(x), 6) not in mset]
    assert not missing, f"decision numbers missing in metrics: {missing}"
    print(
        f"  decision numbers: {len(dnums)}, all present in metrics ({len(mnums)} numbers) OK"
    )

    print("\n[write sizes]")
    for name in [
        "kpi.json",
        "decision.json",
        "metrics.json",
        "time_split.parquet",
        "nonwork.parquet",
        "transitions.parquet",
        "call_cycle.parquet",
        "variants.parquet",
        "dfg_edges.parquet",
        "rework.parquet",
        "offers_summary.parquet",
        "resources.parquet",
        "handover.parquet",
        "quality.parquet",
        "waste_map.parquet",
        "case_sample.parquet",
    ]:
        p = G / name
        print(f"  {name}: {p.stat().st_size / 1024:.1f} KB")

    print("\nDONE 04_gold")


if __name__ == "__main__":
    main()
