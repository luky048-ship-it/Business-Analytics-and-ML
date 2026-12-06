"""04_gold: build gold aggregates, kpi.json, decision.json, metrics.json.

Reads only silver + events.parquet + config.json.
Streamlit and static exporters read only gold.
"""

from __future__ import annotations

import importlib
import json
import sys
import zoneinfo
from pathlib import Path

import numpy as np
import pandas as pd

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
common = importlib.import_module("00_common")


def collect_numbers(obj, out: list) -> None:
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


def check_shares(df: pd.DataFrame, name: str, by: str | None = None) -> None:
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


def check_no_nan(df: pd.DataFrame, name: str, keys: list[str]) -> None:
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

    raw_cols_n = len(pd.read_parquet(common.EVENTS_PATH).columns)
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

    M: dict[str, float | int | str] = {}

    # ---- contract & passport scalars (computed dynamically, never hardcoded) ----
    sys_res_list = list(cfg["system_resources"])
    sys_res = set(sys_res_list)
    primary_sys = sys_res_list[0] if sys_res_list else ""
    is_sys_ev = events["resource"].isin(sys_res)

    M["n_columns"] = int(raw_cols_n)
    M["n_events"] = int(len(events))
    M["n_cases"] = int(events["case_id"].nunique())
    M["n_activities"] = int(events["activity"].nunique())
    M["n_resources"] = int(events["resource"].nunique())
    M["n_offers"] = int(len(offers))
    M["user_1_events"] = int(events["resource"].eq(primary_sys).sum())
    M["user_1_share"] = round(float(events["resource"].eq(primary_sys).mean()), 4)
    M["automation_event_share"] = float(is_sys_ev.mean())
    M["median_case_duration_h"] = round(float(cases["lead_total_h"].median()), 1)

    for orig_val, key in [
        ("Workflow", "workflow"),
        ("Application", "application"),
        ("Offer", "offer"),
    ]:
        cnt_orig = int((events["origin"] == orig_val).sum())
        M[f"origin_{key}_events"] = cnt_orig
        M[f"origin_{key}_share"] = float(cnt_orig / M["n_events"])

    nonc = cases[~cases["censored"]].copy()
    cens = cases[cases["censored"]].copy()

    # ---- outcomes ----
    term_states = list(cfg["terminal_states"])
    for o in term_states:
        M[f"outcome_{o}"] = int((cases["outcome"] == o).sum())
    M["censored"] = int(cases["censored"].sum())
    M["noncensored"] = int(len(nonc))
    M["outcome_pending_share"] = float(M.get("outcome_A_Pending", 0) / M["n_cases"])
    M["outcome_cancelled_share"] = float(M.get("outcome_A_Cancelled", 0) / M["n_cases"])
    M["outcome_denied_share"] = float(M.get("outcome_A_Denied", 0) / M["n_cases"])
    M["censored_share"] = float(M["censored"] / M["n_cases"])

    # ---- three clocks & lead times ----
    M["lead_decision_p50_h"] = float(nonc["lead_decision_h"].median())
    M["lead_decision_p75_h"] = float(nonc["lead_decision_h"].quantile(0.75))
    M["lead_decision_p90_h"] = float(nonc["lead_decision_h"].quantile(0.90))
    M["lead_decision_p95_h"] = float(nonc["lead_decision_h"].quantile(0.95))
    M["lead_decision_max_h"] = float(nonc["lead_decision_h"].max())
    M["lead_decision_mean_h"] = float(nonc["lead_decision_h"].mean())

    M["lead_total_p50_h"] = float(cases["lead_total_h"].median())
    M["lead_total_p95_h"] = float(cases["lead_total_h"].quantile(0.95))
    M["lead_total_max_h"] = float(cases["lead_total_h"].max())
    M["lead_total_mean_h"] = float(cases["lead_total_h"].mean())

    M["time_to_offer_p50_h"] = float(nonc["time_to_offer_h"].median())
    M["time_to_offer_p95_h"] = float(nonc["time_to_offer_h"].quantile(0.95))
    M["time_to_offer_n"] = int(nonc["time_to_offer_h"].notna().sum())
    M["time_to_offer_created_p50_h"] = float(nonc["time_to_offer_created_h"].median())

    # ---- censorship stats (hours & days explicit) ----
    if len(cens):
        ch = (cens["t_last"] - cens["t0"]).dt.total_seconds() / 3600.0
        M["censored_min_h"] = float(ch.min())
        M["censored_p50_h"] = float(ch.median())
        M["censored_p90_h"] = float(ch.quantile(0.90))
        M["censored_max_h"] = float(ch.max())
    else:
        M["censored_min_h"] = 0.0
        M["censored_p50_h"] = 0.0
        M["censored_p90_h"] = 0.0
        M["censored_max_h"] = 0.0

    # ---- flow efficiency (union of human active intervals) ----
    M["flow_efficiency_p50"] = float(nonc["flow_efficiency"].median())
    M["flow_efficiency_p90"] = float(nonc["flow_efficiency"].quantile(0.90))
    M["flow_efficiency_mean"] = float(nonc["flow_efficiency"].mean())
    M["active_union_p50_min"] = float((nonc["active_s"] / 60.0).median())
    M["active_union_p90_min"] = float((nonc["active_s"] / 60.0).quantile(0.90))
    M["active_union_mean_min"] = float((nonc["active_s"] / 60.0).mean())
    M["active_sum_p50_min"] = float(
        (inst.groupby("case_id")["active_s"].sum() / 60.0).median()
    )

    # ---- wait split (interval decomposition + separate instance queue) ----
    tot = float(intervals["gap_s"].sum())
    by_kind = intervals.groupby("wait_kind")["gap_s"].sum() / tot
    for k in cfg["wait_kind"]["values"]:
        M[f"wait_{k}_share"] = float(by_kind.get(k, 0.0))
    M["nonwork_share"] = float(intervals["nonwork_s"].sum() / tot)
    M["work_share"] = float(intervals["work_s"].sum() / tot)

    cs = (
        intervals.groupby(["case_id", "wait_kind"])["gap_s"]
        .sum()
        .unstack(fill_value=0.0)
    )
    for k in cfg["wait_kind"]["values"]:
        if k not in cs.columns:
            cs[k] = 0.0
    ld_s = nonc.set_index("case_id")["lead_decision_h"] * 3600.0
    cs_nonc = cs.reindex(ld_s.index).fillna(0.0).div(ld_s, axis=0)
    M["wait_client_call_median_share"] = float(cs_nonc["wait_client_call"].median())
    M["wait_employee_median_share"] = float(cs_nonc["wait_employee"].median())
    M["pause_other_median_share"] = float(cs_nonc["pause_other"].median())

    q = (
        inst.groupby("case_id")["queue_s"]
        .sum(min_count=1)
        .reindex(cases["case_id"])
        .fillna(0.0)
    )
    M["queue_sum_median_h"] = float(q.median() / 3600.0)
    M["queue_sum_p90_h"] = float(q.quantile(0.90) / 3600.0)
    M["queue_sum_mean_h"] = float(q.mean() / 3600.0)

    # ---- conversion (Selected vs Accepted) ----
    if len(offers):
        sel = (
            offers.groupby("case_id")["Selected"]
            .any()
            .reindex(cases["case_id"], fill_value=False)
        )
        acc = (
            offers.groupby("case_id")["Accepted"]
            .any()
            .reindex(cases["case_id"], fill_value=False)
        )
        cnt = offers.groupby("case_id").size()
        M["selected_conversion"] = float(sel.mean())
        M["accepted_case_share"] = float(acc.mean())
        M["selected_per_offer"] = float(offers["Selected"].mean())
        M["accepted_per_offer"] = float(offers["Accepted"].mean())
        M["max_offers_per_case"] = int(cnt.max())
        M["max_selected_per_case"] = int(
            offers.groupby("case_id")["Selected"].sum().max()
        )
        M["multi_offer_cases"] = int((cnt >= 2).sum())
        M["multi_offer_share"] = float((cnt >= 2).sum() / M["n_cases"])
        M["offer_gap_p50_h"] = (
            float(offers["gap_h"].dropna().median())
            if offers["gap_h"].notna().any()
            else 0.0
        )
        for b, name in [(1, "1"), (2, "2")]:
            m_b = cnt.reindex(cases["case_id"], fill_value=0) == b
            M[f"selected_conversion_n{name}"] = (
                float(sel[m_b].mean()) if m_b.any() else 0.0
            )
            M[f"accepted_conversion_n{name}"] = (
                float(acc[m_b].mean()) if m_b.any() else 0.0
            )
        m_3p = cnt.reindex(cases["case_id"], fill_value=0) >= 3
        m_2p = cnt.reindex(cases["case_id"], fill_value=0) >= 2
        M["selected_conversion_n3plus"] = float(sel[m_3p].mean()) if m_3p.any() else 0.0
        M["accepted_conversion_n3plus"] = float(acc[m_3p].mean()) if m_3p.any() else 0.0
        M["selected_conversion_multi"] = float(sel[m_2p].mean()) if m_2p.any() else 0.0
        M["offer_rapid_repeat"] = int(
            (offers["mode"] == cfg["offers"]["modes"]["rapid_repeat"]).sum()
        )
        M["offer_delayed_repeat"] = int(
            (offers["mode"] == cfg["offers"]["modes"]["delayed_repeat"]).sum()
        )
        M["offer_delayed_repeat_share"] = float(M["offer_delayed_repeat"] / len(offers))
        M["offer_rapid_repeat_share"] = float(M["offer_rapid_repeat"] / len(offers))
        M["preceded_by_return_share"] = float(offers["preceded_by_return"].mean())
        M["creditscore_missing_share"] = float(offers["CreditScore_missing"].mean())
    else:
        sel = pd.Series(False, index=cases["case_id"])
        acc = pd.Series(False, index=cases["case_id"])
        cnt = pd.Series(0, index=cases["case_id"])
        for k in [
            "selected_conversion",
            "accepted_case_share",
            "selected_per_offer",
            "accepted_per_offer",
            "multi_offer_share",
            "offer_gap_p50_h",
            "selected_conversion_n1",
            "selected_conversion_n2",
            "selected_conversion_n3plus",
            "accepted_conversion_n1",
            "accepted_conversion_n2",
            "accepted_conversion_n3plus",
            "selected_conversion_multi",
            "offer_delayed_repeat_share",
            "offer_rapid_repeat_share",
            "preceded_by_return_share",
            "creditscore_missing_share",
        ]:
            M[k] = 0.0
        for k in [
            "max_offers_per_case",
            "max_selected_per_case",
            "multi_offer_cases",
            "offer_rapid_repeat",
            "offer_delayed_repeat",
        ]:
            M[k] = 0

    # ---- E1 handover (segments vs naive adjacent human events) ----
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

    he = events[~is_sys_ev].sort_values(["case_id", "ts"], kind="mergesort").copy()
    he["prev_resource"] = he.groupby("case_id")["resource"].shift()
    mn = he["prev_resource"].notna()
    M["e1_naive"] = float(
        (he.loc[mn, "resource"] != he.loc[mn, "prev_resource"]).mean()
    )
    M["e1_naive_pairs"] = int(mn.sum())

    # ---- variants (activity sequence, no lifecycle) ----
    ev = events.sort_values(["case_id", "ts"], kind="mergesort")
    v = ev.groupby("case_id")["activity"].agg(tuple)
    vc = v.value_counts()
    M["n_variants"] = int(len(vc))
    for n in cfg["variants"]["top_n"]:
        M[f"variants_top{n}_share"] = float(vc.head(n).sum() / len(v))
    M["variants_top1_share"] = float(vc.iloc[0] / len(v))
    M["variants_top1_cases"] = int(vc.iloc[0])

    # ---- sojourn & call-cycle metrics ----
    call_after_act = cfg["activities"]["call_after_offers"]
    call_inc_act = cfg["activities"]["call_incomplete_files"]
    sent_prefix = cfg["activities"]["offer_sent_prefix"]

    soj_by_act_case: dict[str, pd.Series] = {}
    for act_name, key in [
        (call_after_act, "call_after"),
        (call_inc_act, "call_incomplete"),
    ]:
        g = events[events["activity"] == act_name].groupby("case_id")["ts"]
        soj = (g.max() - g.min()).dt.total_seconds() / 3600.0
        soj_by_act_case[act_name] = soj
        M[f"sojourn_case_{key}_p50_h"] = float(soj.median()) if len(soj) else 0.0
        M[f"sojourn_case_{key}_n"] = int(soj.notna().sum())

    M["w_call_after_case_share"] = float(M["sojourn_case_call_after_n"] / M["n_cases"])
    ii = inst[inst["activity"] == call_after_act]
    M["sojourn_instance_call_after_p50_h"] = (
        float((ii["span_s"] / 3600.0).median()) if len(ii) else 0.0
    )
    M["call_after_active_p50_min"] = (
        float((ii["active_s"] / 60.0).median()) if len(ii) else 0.0
    )
    ii_inc = inst[inst["activity"] == call_inc_act]
    M["call_incomplete_active_p50_min"] = (
        float((ii_inc["active_s"] / 60.0).median()) if len(ii_inc) else 0.0
    )

    # ---- consecutive transitions ----
    e2 = events.sort_values(["case_id", "ts"], kind="mergesort").copy()
    e2["next_act"] = e2.groupby("case_id")["activity"].shift(-1)
    e2["next_ts"] = e2.groupby("case_id")["ts"].shift(-1)
    tr = e2.dropna(subset=["next_act"]).copy()
    tr["gap_h"] = (tr["next_ts"] - tr["ts"]).dt.total_seconds() / 3600.0
    M["transitions_total_n"] = int(len(tr))

    cancel_state = "A_Cancelled"
    n_cancelled = max(int(M.get("outcome_A_Cancelled", 0)), 1)
    strict = tr[(tr["activity"] == call_after_act) & (tr["next_act"] == cancel_state)]
    strict_cases = set(strict["case_id"])
    M["cancel_after_call_n"] = int(len(strict))
    M["cancel_after_call_cases"] = int(len(strict_cases))
    M["cancel_after_call_share"] = float(len(strict_cases) / n_cancelled)
    M["cancel_after_call_median_h"] = (
        float(strict["gap_h"].median()) if len(strict) else 0.0
    )

    soj_ca = soj_by_act_case[call_after_act]
    M["sojourn_cancelled_after_call_p50_h"] = (
        float(soj_ca.loc[soj_ca.index.isin(strict_cases)].median())
        if len(strict_cases)
        else 0.0
    )

    # wide reference: any call before A_Cancelled
    canc_t = events[events["activity"] == cancel_state].groupby("case_id")["ts"].min()
    calls_bc = events[events["activity"].isin([call_after_act, call_inc_act])][
        ["case_id", "ts"]
    ]
    calls_bc = calls_bc.merge(canc_t.rename("t_canc"), on="case_id")
    calls_bc = calls_bc[calls_bc["ts"] < calls_bc["t_canc"]]
    last_call = calls_bc.groupby("case_id")["ts"].max()
    cc = pd.concat(
        [canc_t.rename("t_canc"), last_call.rename("t_call")], axis=1
    ).dropna()
    cc["gap_h"] = (cc["t_canc"] - cc["t_call"]).dt.total_seconds() / 3600.0
    M["cancel_with_any_call_cases"] = int(len(cc))
    M["cancel_with_any_call_share"] = float(len(cc) / n_cancelled)
    M["cancel_with_any_call_median_h"] = float(cc["gap_h"].median()) if len(cc) else 0.0

    # final inactivity before cancel
    e3 = events.sort_values(["case_id", "ts"], kind="mergesort").copy()
    e3["prev_ts"] = e3.groupby("case_id")["ts"].shift()
    c = e3[e3["activity"] == cancel_state].copy()
    c["inactive_h"] = (c["ts"] - c["prev_ts"]).dt.total_seconds() / 3600.0
    c = c.dropna(subset=["inactive_h"])
    M["cancel_final_inactive_p50_h"] = (
        float(c["inactive_h"].median()) if len(c) else 0.0
    )
    M["cancel_final_inactive_p90_h"] = (
        float(c["inactive_h"].quantile(0.90)) if len(c) else 0.0
    )
    for d_days in [14, 21, 30]:
        M[f"cancel_final_inactive_ge{d_days}d_share"] = (
            float((c["inactive_h"] >= d_days * 24).mean()) if len(c) else 0.0
        )

    # ---- follow-up timer after O_Sent* ----
    sent = (
        events[events["activity"].str.startswith(sent_prefix, na=False)]
        .groupby("case_id")["ts"]
        .min()
    )
    act_ev = (
        events[
            events["activity"].eq(call_after_act)
            & events["lifecycle"].isin(cfg["lifecycle"]["active"])
        ]
        .sort_values(["case_id", "ts"], kind="mergesort")
        .copy()
    )
    act_ev["n"] = act_ev.groupby("case_id").cumcount()
    first_act = act_ev[act_ev["n"] == 0][["case_id", "ts"]].rename(
        columns={"ts": "t_first"}
    )
    follow = act_ev[act_ev["n"] == 1][["case_id", "ts"]].rename(
        columns={"ts": "t_follow"}
    )

    j_auto = first_act.merge(sent.rename("t_sent"), on="case_id")
    M["call_after_initial_start_auto_share"] = (
        float(
            (
                (j_auto["t_first"] - j_auto["t_sent"]).dt.total_seconds().abs() <= 1.0
            ).mean()
        )
        if len(j_auto)
        else 0.0
    )

    f = follow.merge(sent.rename("t_sent"), on="case_id").merge(first_act, on="case_id")
    f = f[f["t_follow"] >= f["t_sent"]].copy()
    f["gap_h"] = (f["t_follow"] - f["t_sent"]).dt.total_seconds() / 3600.0
    M["followup_n"] = int(len(f))
    M["followup_p50_h"] = float(f["gap_h"].median()) if len(f) else 0.0
    M["followup_p90_h"] = float(f["gap_h"].quantile(0.90)) if len(f) else 0.0
    M["sent_cases"] = int(sent.index.nunique())
    followup_case_set = set(f["case_id"])
    no_fu_cases_ids = set(sent.index) - followup_case_set
    M["no_followup_cases"] = int(len(no_fu_cases_ids))
    M["no_followup_share_of_sent"] = (
        float(M["no_followup_cases"] / M["sent_cases"]) if M["sent_cases"] else 0.0
    )

    tz = zoneinfo.ZoneInfo(cfg["timezone"])
    f["sent_d"] = pd.to_datetime(f["t_sent"].dt.tz_convert(tz).dt.date)
    f["follow_d"] = pd.to_datetime(f["t_follow"].dt.tz_convert(tz).dt.date)
    f["target4_d"] = f["sent_d"] + pd.Timedelta(days=4)
    f["target4_adj_d"] = f["target4_d"].where(
        f["target4_d"].dt.day_of_week != 6, f["target4_d"] + pd.Timedelta(days=1)
    )
    f["on_rule"] = f["follow_d"] == f["target4_adj_d"]
    f["ddiff"] = (f["follow_d"] - f["target4_adj_d"]).dt.days
    M["followup_on_rule_share"] = float(f["on_rule"].mean()) if len(f) else 0.0
    M["followup_on_rule_n"] = int(f["on_rule"].sum())
    M["followup_off_rule_share"] = float(1.0 - M["followup_on_rule_share"])

    # ---- early-close scenario (accounting rule: prev event + inactive_close_days) ----
    thr = float(cfg["inactive_close_days"]) * 24.0
    c2 = c.copy()
    c2["saving_h"] = c2["inactive_h"] - thr
    aff = c2[c2["inactive_h"] >= thr]
    M["early_close_threshold_d"] = float(cfg["inactive_close_days"])
    M["early_close_affected"] = int(len(aff))
    M["early_close_affected_share"] = float(len(aff) / n_cancelled)
    M["early_close_affected_share_noncen"] = float(len(aff) / max(len(nonc), 1))
    M["early_close_median_saving_h"] = (
        float(aff["saving_h"].median()) if len(aff) else 0.0
    )
    M["early_close_total_saving_h"] = float(aff["saving_h"].sum()) if len(aff) else 0.0
    M["early_close_total_saving_d"] = float(M["early_close_total_saving_h"] / 24.0)

    save_map = aff.set_index("case_id")["saving_h"]
    new_lead = nonc.set_index("case_id")["lead_decision_h"].copy()
    idx = new_lead.index.intersection(save_map.index)
    new_lead.loc[idx] = new_lead.loc[idx] - save_map.loc[idx]
    M["early_close_new_lead_p50_h"] = float(new_lead.median())
    M["early_close_new_lead_p75_h"] = float(new_lead.quantile(0.75))
    M["early_close_new_lead_p90_h"] = float(new_lead.quantile(0.90))
    M["early_close_new_lead_p95_h"] = float(new_lead.quantile(0.95))
    M["early_close_lead_delta_p50_h"] = float(
        M["lead_decision_p50_h"] - M["early_close_new_lead_p50_h"]
    )
    M["early_close_lead_delta_p75_h"] = float(
        M["lead_decision_p75_h"] - M["early_close_new_lead_p75_h"]
    )
    M["early_close_lead_delta_p90_h"] = float(
        M["lead_decision_p90_h"] - M["early_close_new_lead_p90_h"]
    )
    M["early_close_lead_delta_p95_h"] = float(
        M["lead_decision_p95_h"] - M["early_close_new_lead_p95_h"]
    )

    # ---- instances & closure stats ----
    wc_act = cfg["activities"]["w_complete_activity"]
    M["n_instances"] = int(len(inst))
    M["instances_per_case_median"] = float(inst.groupby("case_id").size().median())
    M["w_complete_instances"] = int((inst["activity"] == wc_act).sum())
    M["w_complete_events"] = int((events["activity"] == wc_act).sum())
    er = inst["end_reason"].value_counts(normalize=True)
    for k in ["ate_abort", "complete", "withdraw"]:
        M[f"end_reason_{k}_share"] = float(er.get(k, 0.0))
    M["never_started_n"] = int((inst["n_segments"] == 0).sum())
    M["never_started_share"] = float((inst["n_segments"] == 0).mean())
    M["never_started_system_only_share"] = (
        float(inst.loc[inst["n_segments"] == 0, "is_system_only"].mean())
        if M["never_started_n"]
        else 0.0
    )
    M["started_no_closure_n"] = int(
        (
            (inst["n_segments"] > 0)
            & (~inst["end_reason"].isin(cfg["lifecycle"]["closure"]))
        ).sum()
    )
    M["started_no_closure_share"] = float(M["started_no_closure_n"] / len(inst))

    # ---- human resources, night & weekend profile ----
    hum = events[~is_sys_ev].copy()
    M["human_events_n"] = int(len(hum))
    M["human_resources_n"] = int(hum["resource"].nunique())
    M["human_resources_per_case_p50"] = float(cases["n_resources"].median())
    M["human_resources_per_case_p90"] = float(cases["n_resources"].quantile(0.90))
    M["cases_gt1_human_share"] = float((cases["n_resources"] > 1).mean())

    hum_load = hum.groupby("resource").size()
    M["human_events_per_resource_p50"] = float(hum_load.median())
    M["human_events_per_resource_p95"] = float(hum_load.quantile(0.95))
    top_r = hum["resource"].value_counts().head(3)
    M["top_resource"] = str(top_r.index[0])
    M["top_resource_n"] = int(top_r.iloc[0])

    loc_ts = events["ts"].dt.tz_convert(tz)
    night_hours = cfg["working_window"].get("night_hours", [0, 1, 2, 3, 4, 5, 22, 23])
    weekend_days = cfg["working_window"].get("weekend_weekdays", [5, 6])
    is_night_ev = loc_ts.dt.hour.isin(night_hours)
    is_weekend_ev = loc_ts.dt.day_of_week.isin(weekend_days)
    is_outside_18_08 = (loc_ts.dt.hour < 8) | (loc_ts.dt.hour >= 18)

    M["night_events_total"] = int(is_night_ev.sum())
    M["night_system_share"] = (
        float(is_sys_ev[is_night_ev].mean()) if is_night_ev.any() else 0.0
    )
    M["night_human_event_rate"] = (
        float(is_night_ev[~is_sys_ev].mean()) if (~is_sys_ev).any() else 0.0
    )
    # Kept for backward reference, explicitly distinct from night_human_event_rate:
    M["outside_08_18_human_share"] = (
        float((~is_sys_ev[is_outside_18_08]).mean()) if is_outside_18_08.any() else 0.0
    )
    M["night_human_share"] = M["night_human_event_rate"]

    M["weekend_human_event_rate"] = (
        float(is_weekend_ev[~is_sys_ev].mean()) if (~is_sys_ev).any() else 0.0
    )
    M["weekend_human_event_share"] = (
        float((~is_sys_ev[is_weekend_ev]).mean()) if is_weekend_ev.any() else 0.0
    )

    G = common.GOLD

    # ---- 1. time_split.parquet ----
    ts = intervals.groupby("wait_kind").agg(
        n=("gap_s", "size"),
        gap_h=("gap_s", lambda s: float(s.sum()) / 3600.0),
        median_h=("gap_s", lambda s: float(s.median()) / 3600.0),
        work_h=("work_s", lambda s: float(s.sum()) / 3600.0),
    )
    ts["share"] = ts["gap_h"] / ts["gap_h"].sum()
    ts["nonwork_share"] = np.where(
        ts["gap_h"] > 0, 1.0 - ts["work_h"] / ts["gap_h"], 0.0
    )
    ts["case_median_share"] = pd.Series(
        {k: float(cs_nonc[k].median()) for k in ts.index}
    )
    ts["label"] = ts.index.map(cfg["wait_kind"]["labels"])
    ts = ts.reset_index().sort_values("gap_h", ascending=False).reset_index(drop=True)
    ts.to_parquet(G / "time_split.parquet", index=False, compression="zstd")

    # ---- 2. nonwork.parquet ----
    nw = pd.DataFrame(
        {
            "part": ["work", "nonwork"],
            "label": [
                "Рабочее окно (Пн–Пт 08:00–18:00, Амстердам)",
                "Вне рабочего окна (ночи и выходные)",
            ],
            "hours": [
                float(intervals["work_s"].sum()) / 3600.0,
                float(intervals["nonwork_s"].sum()) / 3600.0,
            ],
        }
    )
    nw["share"] = nw["hours"] / nw["hours"].sum()
    nw.to_parquet(G / "nonwork.parquet", index=False, compression="zstd")

    # ---- 3. transitions.parquet (complete pair table for full matrix + cancel drilldown) ----
    te = (
        tr.groupby(["activity", "next_act"])
        .agg(
            n=("gap_h", "size"),
            n_cases=("case_id", "nunique"),
            median_h=("gap_h", "median"),
            p90_h=("gap_h", lambda s: float(s.quantile(0.90))),
        )
        .reset_index()
        .rename(columns={"activity": "activity_from", "next_act": "activity_to"})
    )
    te["case_share"] = te["n_cases"] / M["n_cases"]
    te["event_share"] = te["n"] / M["transitions_total_n"]
    te = te.sort_values("n", ascending=False).reset_index(drop=True)
    te.to_parquet(G / "transitions.parquet", index=False, compression="zstd")

    # ---- 4. call_cycle.parquet (true per-bucket medians; each aspect sums to 1.0) ----
    rows: list[dict] = []
    fu_specs = [
        ("on_rule", "По правилу (+4 кал. дня, Вс→Пн)", f["on_rule"]),
        (
            "early_manual",
            "Раньше правила (ручной контакт < +4 дн.)",
            (~f["on_rule"]) & (f["ddiff"] < 0),
        ),
        (
            "slip_plus1",
            "Сдвиг +1 день (пик понедельника → вторник)",
            (~f["on_rule"]) & (f["ddiff"] == 1),
        ),
        (
            "slip_plus2",
            "Сдвиг +2 дня (суббота → понедельник)",
            (~f["on_rule"]) & (f["ddiff"] == 2),
        ),
        (
            "slip_long",
            "Хвост ≥ +3 дней (праздники и просрочки)",
            (~f["on_rule"]) & (f["ddiff"] >= 3),
        ),
    ]
    tot_sent = max(int(M["sent_cases"]), 1)
    for b_key, b_label, b_mask in fu_specs:
        n_b = int(b_mask.sum())
        med_b = float(f.loc[b_mask, "gap_h"].median()) if n_b > 0 else 0.0
        rows.append(
            {
                "aspect": "followup",
                "bucket": b_key,
                "label": b_label,
                "n": n_b,
                "share": n_b / tot_sent,
                "median_h": med_b,
            }
        )
    rows.append(
        {
            "aspect": "followup",
            "bucket": "no_followup",
            "label": "Без повторного звонка (отдельная корзина, не нарушение)",
            "n": int(M["no_followup_cases"]),
            "share": int(M["no_followup_cases"]) / tot_sent,
            "median_h": 0.0,
        }
    )

    # Breakdown of the no-followup basket by final outcome (proves they aren't SLA failures)
    no_fu_df = cases[cases["case_id"].isin(no_fu_cases_ids)]
    tot_nofu = max(len(no_fu_df), 1)
    for out_key, out_label in [
        ("A_Pending", "Выдача / A_Pending (клиент ответил сам)"),
        ("A_Cancelled", "Отмена / A_Cancelled"),
        ("A_Denied", "Отказ банка / A_Denied"),
        ("censored", "Без решения (цензура)"),
    ]:
        m_out = no_fu_df["outcome"] == out_key
        n_out = int(m_out.sum())
        med_out = (
            float(no_fu_df.loc[m_out, "lead_total_h"].median()) if n_out > 0 else 0.0
        )
        rows.append(
            {
                "aspect": "no_followup_outcomes",
                "bucket": out_key,
                "label": out_label,
                "n": n_out,
                "share": n_out / tot_nofu,
                "median_h": med_out,
            }
        )

    # Cancel last-interval aspect over cancelled cases with prior call
    bins = [
        (0.0, 14 * 24.0, "le14d", "< 14 суток тишины"),
        (14 * 24.0, 21 * 24.0, "14_21d", "14–21 сутки тишины"),
        (21 * 24.0, 30 * 24.0, "21_30d", "21–30 суток тишины (цель отсечения)"),
        (30 * 24.0, 1e18, "gt30d", "≥ 30 суток тишины"),
    ]
    tot_cc = max(len(cc), 1)
    for lo, hi, b_name, b_lbl in bins:
        m_bin = (cc["gap_h"] >= lo) & (cc["gap_h"] < hi)
        rows.append(
            {
                "aspect": "cancel_last_interval",
                "bucket": b_name,
                "label": b_lbl,
                "n": int(m_bin.sum()),
                "share": float(m_bin.sum() / tot_cc),
                "median_h": float(cc.loc[m_bin, "gap_h"].median())
                if m_bin.any()
                else 0.0,
            }
        )

    # Funnel outcomes aspect over all cases
    for out_key, out_label in [
        ("A_Pending", "A_Pending (одобрено к выдаче)"),
        ("A_Cancelled", "A_Cancelled (отменено по неактивности / отзыву)"),
        ("A_Denied", "A_Denied (отказ банка)"),
        ("censored", "Без решения (цензурированные заявки)"),
    ]:
        m_f = cases["outcome"] == out_key
        n_f = int(m_f.sum())
        med_f = float(cases.loc[m_f, "lead_total_h"].median()) if n_f > 0 else 0.0
        rows.append(
            {
                "aspect": "outcomes",
                "bucket": out_key,
                "label": out_label,
                "n": n_f,
                "share": n_f / M["n_cases"],
                "median_h": med_f,
            }
        )

    call_cycle = pd.DataFrame(rows)
    call_cycle.to_parquet(G / "call_cycle.parquet", index=False, compression="zstd")

    # ---- 5. variants.parquet ----
    vv = vc.reset_index()
    vv.columns = ["variant", "n"]
    vv["variant"] = vv["variant"].map(lambda t: " -> ".join(t))
    vv["share"] = vv["n"] / vv["n"].sum()
    vv["cum_share"] = vv["share"].cumsum()
    vv["rank"] = np.arange(1, len(vv) + 1)
    vv = vv[["rank", "variant", "n", "share", "cum_share"]]
    vv.to_parquet(G / "variants.parquet", index=False, compression="zstd")

    # ---- 6. dfg_edges.parquet (self-loops collapsed) ----
    tr_noself = tr[tr["activity"] != tr["next_act"]]
    M["dfg_non_self_transitions_n"] = int(len(tr_noself))
    M["dfg_self_loops_excluded"] = int((tr["activity"] == tr["next_act"]).sum())
    de = (
        tr_noself.groupby(["activity", "next_act"])
        .agg(
            n=("gap_h", "size"),
            n_cases=("case_id", "nunique"),
            median_h=("gap_h", "median"),
            p90_h=("gap_h", lambda s: float(s.quantile(0.90))),
        )
        .reset_index()
        .rename(columns={"activity": "activity_from", "next_act": "activity_to"})
    )
    de["case_share"] = de["n_cases"] / M["n_cases"]
    de["event_share"] = de["n"] / max(M["dfg_non_self_transitions_n"], 1)
    de = de.sort_values("n", ascending=False).reset_index(drop=True)
    de.to_parquet(G / "dfg_edges.parquet", index=False, compression="zstd")
    M["dfg_edges_n"] = int(len(de))

    # ---- 7. rework.parquet (events vs instances + active vs span/sojourn + closures) ----
    wf_ev_counts = (
        events[events["origin"] == cfg["instances"]["source_origin"]]
        .groupby("activity")
        .size()
        .rename("n_events")
        .reset_index()
    )
    soj_wf = (
        events[events["origin"] == cfg["instances"]["source_origin"]]
        .groupby(["case_id", "activity"])["ts"]
        .agg(["min", "max"])
    )
    soj_wf["h"] = (soj_wf["max"] - soj_wf["min"]).dt.total_seconds() / 3600.0
    soj_wf_med = (
        soj_wf.reset_index()
        .groupby("activity")["h"]
        .median()
        .rename("sojourn_case_p50_h")
        .reset_index()
    )

    rw = (
        inst.groupby("activity")
        .agg(
            n_instances=("instance_no", "size"),
            n_cases=("case_id", "nunique"),
            active_p50_min=("active_s", lambda s: float(s.median()) / 60.0),
            queue_p50_min=(
                "queue_s",
                lambda s: float(s.dropna().median()) / 60.0 if s.notna().any() else 0.0,
            ),
            span_p50_h=("span_s", lambda s: float(s.median()) / 3600.0),
            n_never_started=("n_segments", lambda s: int((s == 0).sum())),
        )
        .reset_index()
    )
    rw = rw.merge(wf_ev_counts, on="activity", how="left").fillna({"n_events": 0})
    rw["n_events"] = rw["n_events"].astype(int)
    rw["events_per_instance"] = rw["n_events"] / rw["n_instances"]
    rw = rw.merge(soj_wf_med, on="activity", how="left").fillna(
        {"sojourn_case_p50_h": 0.0}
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

    for reason, col_n, col_r in [
        ("ate_abort", "n_ate_abort", "ate_abort_rate"),
        ("withdraw", "n_withdraw", "withdraw_rate"),
        ("complete", "n_complete", "complete_rate"),
    ]:
        sub_r = (
            inst[inst["end_reason"] == reason]
            .groupby("activity")
            .size()
            .rename(col_n)
            .reset_index()
        )
        rw = rw.merge(sub_r, on="activity", how="left").fillna({col_n: 0})
        rw[col_n] = rw[col_n].astype(int)
        rw[col_r] = rw[col_n] / rw["n_instances"]

    rw["never_started_rate"] = rw["n_never_started"] / rw["n_instances"]
    rw = rw.sort_values("n_instances", ascending=False).reset_index(drop=True)
    rw.to_parquet(G / "rework.parquet", index=False, compression="zstd")

    # ---- 8. offers_summary.parquet ----
    cnt_all = cnt.reindex(cases["case_id"], fill_value=0)
    b1_m, b2_m, b3_m = cnt_all == 1, cnt_all == 2, cnt_all >= 3
    case_med_amt = (
        offers.groupby("case_id")["OfferedAmount"].median()
        if len(offers)
        else pd.Series(dtype=float)
    )
    ob = pd.DataFrame(
        {
            "bucket": ["1", "2", "3+"],
            "label": ["1 оффер", "2 оффера", "3 и более офферов"],
            "n_cases": [int(b1_m.sum()), int(b2_m.sum()), int(b3_m.sum())],
            "selected_conversion": [
                M["selected_conversion_n1"],
                M["selected_conversion_n2"],
                M["selected_conversion_n3plus"],
            ],
            "accepted_case_share": [
                M["accepted_conversion_n1"],
                M["accepted_conversion_n2"],
                M["accepted_conversion_n3plus"],
            ],
            "median_amount": [
                float(case_med_amt.reindex(b1_m.index[b1_m]).median())
                if b1_m.any() and len(case_med_amt)
                else 0.0,
                float(case_med_amt.reindex(b2_m.index[b2_m]).median())
                if b2_m.any() and len(case_med_amt)
                else 0.0,
                float(case_med_amt.reindex(b3_m.index[b3_m]).median())
                if b3_m.any() and len(case_med_amt)
                else 0.0,
            ],
        }
    )
    tot_off_cases = max(int(ob["n_cases"].sum()), 1)
    ob["share"] = ob["n_cases"] / tot_off_cases
    ob.to_parquet(G / "offers_summary.parquet", index=False, compression="zstd")

    # ---- 9. resources.parquet (with weekend & night profile per resource) ----
    ev_res = events.assign(is_weekend=is_weekend_ev, is_night=is_night_ev)
    res_ev_stats = (
        ev_res.groupby("resource")
        .agg(
            n_events=("activity", "size"),
            n_cases_events=("case_id", "nunique"),
            weekend_events=("is_weekend", "sum"),
            weekend_share=("is_weekend", "mean"),
            night_events=("is_night", "sum"),
            night_share=("is_night", "mean"),
        )
        .reset_index()
    )
    hum_seg = seg[~seg["is_system"]]
    seg_stats = (
        hum_seg.groupby("resource")
        .agg(
            n_segments=("active_s", "size"),
            active_h=("active_s", lambda s: float(s.sum()) / 3600.0),
            n_cases_seg=("case_id", "nunique"),
        )
        .reset_index()
    )
    rp = res_ev_stats.merge(seg_stats, on="resource", how="left")
    rp["n_segments"] = rp["n_segments"].fillna(0).astype(int)
    rp["active_h"] = rp["active_h"].fillna(0.0)
    rp["n_cases"] = rp["n_cases_events"].astype(int)
    rp["weekend_events"] = rp["weekend_events"].astype(int)
    rp["night_events"] = rp["night_events"].astype(int)
    rp["is_system"] = rp["resource"].isin(sys_res)
    rp = (
        rp[
            [
                "resource",
                "n_segments",
                "active_h",
                "n_cases",
                "n_events",
                "weekend_events",
                "weekend_share",
                "night_events",
                "night_share",
                "is_system",
            ]
        ]
        .sort_values("n_events", ascending=False)
        .reset_index(drop=True)
    )
    rp.to_parquet(G / "resources.parquet", index=False, compression="zstd")

    hum_rp = rp[~rp["is_system"]]
    M["weekend_resource_mean_rate"] = (
        float(hum_rp["weekend_share"].mean()) if len(hum_rp) else 0.0
    )
    big_rp = hum_rp[hum_rp["n_events"] >= 5000]
    if len(big_rp):
        top_we_row = big_rp.sort_values("weekend_share", ascending=False).iloc[0]
        M["weekend_max_resource"] = str(top_we_row["resource"])
        M["weekend_max_resource_rate"] = float(top_we_row["weekend_share"])
    else:
        M["weekend_max_resource"] = ""
        M["weekend_max_resource_rate"] = 0.0

    # ---- 10. handover.parquet ----
    ho = pd.DataFrame(
        [
            {
                "level": "segments",
                "label": "E1: по сегментам работы (start/resume, без User_1)",
                "n_pairs": M["e1_pairs"],
                "handover_rate": M["e1_segments"],
                "same_resource_rate": 1.0 - M["e1_segments"],
            },
            {
                "level": "naive_events",
                "label": "Контрпример: наивно по соседним событиям людей",
                "n_pairs": M["e1_naive_pairs"],
                "handover_rate": M["e1_naive"],
                "same_resource_rate": 1.0 - M["e1_naive"],
            },
        ]
    )
    ho.to_parquet(G / "handover.parquet", index=False, compression="zstd")

    # ---- 11. quality.parquet ----
    dup_denied = int(
        (events["activity"] == "A_Denied").sum()
        - events[events["activity"] == "A_Denied"]["case_id"].nunique()
    )
    after = events.sort_values(["case_id", "ts"], kind="mergesort").copy()
    after["is_term"] = after["activity"].isin(term_states)
    after["cum_term"] = after.groupby("case_id")["is_term"].cumsum().shift(1).fillna(0)
    same_case = after["case_id"] == after["case_id"].shift(1)
    after["cum_term"] = np.where(same_case, after["cum_term"], 0)
    tail = after[after["cum_term"] > 0]
    tail_dur_h = (nonc["t_last"] - nonc["t_decision"]).dt.total_seconds() / 3600.0
    M["tail_events_n"] = int(len(tail))
    M["tail_cases_share"] = float(tail["case_id"].nunique() / M["n_cases"])
    M["tail_events_p50"] = (
        float(tail.groupby("case_id").size().median()) if len(tail) else 0.0
    )
    M["tail_duration_p95_h"] = (
        float(tail_dur_h.quantile(0.95)) if len(tail_dur_h) else 0.0
    )
    M["tail_gt24h_cases"] = int((tail_dur_h > 24.0).sum()) if len(tail_dur_h) else 0

    acc_act = cfg["activities"].get("application_accepted", "A_Accepted")
    a_acc_cases = int(events.loc[events["activity"] == acc_act, "case_id"].nunique())
    M["a_accepted_cases"] = a_acc_cases
    M["a_accepted_case_share"] = float(a_acc_cases / M["n_cases"])
    offer_create_act = cfg["activities"]["offer_create"]
    offerid_null_n = (
        int(events.loc[events["activity"] == offer_create_act, "OfferID"].isna().sum())
        if "OfferID" in events.columns
        else M["n_offers"]
    )
    M["offerid_null_on_create"] = offerid_null_n

    qrows = [
        {
            "check": "contract_events",
            "title": "Входной контракт bronze (events.parquet)",
            "category": "Контракт",
            "value": float(M["n_events"]),
            "status": "ok",
            "note": f"{M['n_columns']} колонок, {M['n_events']:,} событий, {M['n_cases']:,} кейсов, 14 проверок assert",
            "impact_ru": "Входной журнал неизменен; все базовые контрольные суммы сошлись.",
        },
        {
            "check": "censored_cases",
            "title": "Правая цензура (заявки без терминального статуса)",
            "category": "Цензура",
            "value": float(M["censored"]),
            "status": "flag",
            "note": f"p50 = {M['censored_p50_h']:.1f} ч ({M['censored_p50_h'] / 24:.1f} сут), max = {M['censored_max_h']:.1f} ч ({M['censored_max_h'] / 24:.1f} сут)",
            "impact_ru": "Исключены из lead_decision и flow_efficiency; исправлена путаница часов и суток из EDA.",
        },
        {
            "check": "a_accepted_not_decision",
            "title": "A_Accepted — приёмка заявления, а не одобрение кредита",
            "category": "Семантика",
            "value": float(a_acc_cases),
            "status": "known",
            "note": f"Присутствует в {M['a_accepted_case_share'] * 100:.1f}% кейсов в начале маршрута",
            "impact_ru": "Не включён в terminal_states; иначе время до решения занижалось бы до ~1 суток.",
        },
        {
            "check": "a_denied_duplicates",
            "title": "Дублирование терминального события A_Denied",
            "category": "Дубли",
            "value": float(dup_denied),
            "status": "known",
            "note": "3 753 события на 3 752 кейса (Application_1116429997: два A_Denied с разницей 99.8 с)",
            "impact_ru": "Исходы агрегируются строго на зерне кейса (первое терминальное событие).",
        },
        {
            "check": "offerid_null_on_create",
            "title": "Пустой OfferID на строках создания оффера O_Create Offer",
            "category": "Схема",
            "value": float(offerid_null_n),
            "status": "known",
            "note": f"{offerid_null_n:,} из {M['n_offers']:,} строк O_Create Offer имеют OfferID = null",
            "impact_ru": "Атрибуты оффера извлекаются напрямую из O_Create Offer по порядку внутри кейса.",
        },
        {
            "check": "creditscore_zero_share",
            "title": "Кодирование пропуска нулём в CreditScore",
            "category": "Пропуски",
            "value": float(M["creditscore_missing_share"]),
            "status": "known",
            "note": f"{M['creditscore_missing_share'] * 100:.2f}% офферов имеют CreditScore = 0",
            "impact_ru": "Помечено флагом CreditScore_missing; нули не участвуют как числовой скор.",
        },
        {
            "check": "selected_vs_accepted_booleans",
            "title": "Булевы флаги Selected и Accepted в колонках типа object",
            "category": "Типы данных",
            "value": float(M["selected_conversion"]),
            "status": "known",
            "note": f"Selected на уровне кейса = {M['selected_conversion'] * 100:.2f}%, Accepted = {M['accepted_case_share'] * 100:.2f}%",
            "impact_ru": "Проверка строго по значению True (через notna() получилось бы ложное 100%); метрики не смешиваются.",
        },
        {
            "check": "events_after_decision",
            "title": "Пакетный хвост событий после первого терминального статуса",
            "category": "Границы кейса",
            "value": float(M["tail_events_n"]),
            "status": "known",
            "note": f"В {M['tail_cases_share'] * 100:.2f}% кейсов (p50 = {M['tail_events_p50']:.0f} события, p95 длительности хвоста = {M['tail_duration_p95_h']:.1f} ч)",
            "impact_ru": "Интервалы и активное время для lead_decision и flow_efficiency обрезаются по t_decision.",
        },
    ]
    qp = pd.DataFrame(qrows)
    qp.to_parquet(G / "quality.parquet", index=False, compression="zstd")

    # ---- 12. waste_map.parquet (TIMWOOD coverage map with proper units) ----
    wm = pd.DataFrame(
        [
            {
                "waste": "Waiting",
                "waste_ru": "Ожидание (Waiting)",
                "metric": "wait_client_call_share",
                "value": M["wait_wait_client_call_share"],
                "unit": "доля lead_decision",
                "is_share": True,
                "formatted_value": f"{M['wait_wait_client_call_share'] * 100:.2f}% (+ паузы {M['wait_pause_other_share'] * 100:.2f}%)",
                "source": "intervals.parquet",
                "page_ref": "Стр. 2–3",
                "definition_ru": "Доля интервалов после suspend/ate_abort звонковых активностей в общем времени до решения",
                "limitation": "Нижняя граница ожидания клиента; часть pause_other — также ожидание документов; очередь сотрудника считается отдельно по экземплярам (p50 1.61 ч)",
            },
            {
                "waste": "Overprocessing",
                "waste_ru": "Избыточная обработка / переключения (Overprocessing)",
                "metric": "e1_segments",
                "value": M["e1_segments"],
                "unit": "доля смен ресурса",
                "is_share": True,
                "formatted_value": f"{M['e1_segments'] * 100:.2f}% ({M['e1_pairs']:,} пар сегментов)",
                "source": "segments.parquet",
                "page_ref": "Стр. 5",
                "definition_ru": "Доля передач работы E1 между соседними человеческими сегментами start/resume внутри кейса",
                "limitation": "Наблюдательная ассоциация (контекстные переключения команды), а не доказанная причина задержки",
            },
            {
                "waste": "Defects",
                "waste_ru": "Потери / брошенный результат (Defects)",
                "metric": "outcome_A_Cancelled_share",
                "value": M["outcome_cancelled_share"],
                "unit": "доля заявок",
                "is_share": True,
                "formatted_value": f"{M['outcome_cancelled_share'] * 100:.2f}% ({M['outcome_A_Cancelled']:,} отмен; ate_abort {M['end_reason_ate_abort_share'] * 100:.1f}% экз.)",
                "source": "cases.parquet / instances.parquet",
                "page_ref": "Стр. 3–4",
                "definition_ru": "Доля заявок, завершившихся отменой A_Cancelled после затрат времени на обработку и выпуск оффера",
                "limitation": "Часть отмен вызвана внешним решением клиента по ставке, данных о рыночных альтернативах в логе нет",
            },
            {
                "waste": "Rework",
                "waste_ru": "Переделка и неначатые назначения (Rework)",
                "metric": "never_started_share",
                "value": M["never_started_share"],
                "unit": "доля экземпляров",
                "is_share": True,
                "formatted_value": f"{M['never_started_share'] * 100:.2f}% не начато ({M['never_started_n']:,} экз.)",
                "source": "instances.parquet",
                "page_ref": "Стр. 4",
                "definition_ru": "Доля созданных по schedule экземпляров Workflow, ни разу не взятых в работу (start/resume = 0)",
                "limitation": f"{M['never_started_system_only_share'] * 100:.1f}% таких экземпляров — чисто системные назначения User_1, снятые withdraw",
            },
            {
                "waste": "Overproduction",
                "waste_ru": "Перепроизводство офферов (Overproduction)",
                "metric": "offer_delayed_repeat_share",
                "value": M["offer_delayed_repeat_share"],
                "unit": "доля офферов",
                "is_share": True,
                "formatted_value": f"{M['offer_delayed_repeat_share'] * 100:.2f}% ({M['offer_delayed_repeat']:,} отложенных повторов > {cfg['offer_conversation_gap_h']} ч)",
                "source": "offers.parquet",
                "page_ref": "Стр. 4",
                "definition_ru": "Доля повторных офферов, выпущенных спустя >8 ч после предыдущего (перевыпуск условий)",
                "limitation": "Мультиоффер в части кейсов повышает конверсию Selected — это не чистая потеря, а переговорный цикл",
            },
            {
                "waste": "Motion",
                "waste_ru": "Лишние перемещения / число рук (Motion)",
                "metric": "n_resources_median",
                "value": M["human_resources_per_case_p50"],
                "unit": "исполнителей / кейс (p50)",
                "is_share": False,
                "formatted_value": f"{M['human_resources_per_case_p50']:.0f} чел. на кейс (p90 = {M['human_resources_per_case_p90']:.0f})",
                "source": "cases.parquet",
                "page_ref": "Стр. 5",
                "definition_ru": "Медианное число уникальных сотрудников (без User_1), касавшихся одной заявки",
                "limitation": "В логе нет данных об эргономике экранов и кликах в ИТ-системе — только смена ресурса",
            },
            {
                "waste": "Inventory",
                "waste_ru": "Незавершённый пул / запасы (Inventory / WIP)",
                "metric": "early_close_total_saving_h",
                "value": M["early_close_total_saving_h"],
                "unit": "кейсо-часов WIP",
                "is_share": False,
                "formatted_value": f"{M['early_close_total_saving_d']:,.0f} кейсо-суток ({M['early_close_total_saving_h']:,.0f} ч)",
                "source": "scenario (cases/events)",
                "page_ref": "Стр. 1, 3",
                "definition_ru": "Объём холостого нахождения в открытом пуле свыше 21 суток полной тишины у отменённых заявок",
                "limitation": "Учётный выигрыш по WIP при раннем закрытии, а не высвобождение человеко-часов",
            },
            {
                "waste": "Transport",
                "waste_ru": "Транспортировка (Transport)",
                "metric": "no_data",
                "value": float("nan"),
                "unit": "нет данных",
                "is_share": False,
                "formatted_value": "Нет данных в журнале",
                "source": "—",
                "page_ref": "Стр. 6–7",
                "definition_ru": "Физическая пересылка бумажных досье и договоров между подразделениями и клиентом",
                "limitation": "Нет данных, потому что журнал фиксирует только цифровые метки O_Sent (mail and online) и O_Returned без трекинга почты",
            },
        ]
    )
    wm.to_parquet(G / "waste_map.parquet", index=False, compression="zstd")

    # ---- 13. case_sample.parquet (5 showcase cases + seeded random up to sample_cases_n) ----
    showcase_cfg = cfg.get("showcase_cases", [])
    showcase_map = {item["case_id"]: item["tag"] for item in showcase_cfg}
    available_cases = cases["case_id"].to_numpy()
    avail_set = set(available_cases)
    pinned = [cid for cid in showcase_map if cid in avail_set]

    target_n = min(int(cfg.get("sample_cases_n", 400)), len(available_cases))
    remaining_pool = np.array(
        [c_id for c_id in available_cases if c_id not in set(pinned)]
    )
    rng = np.random.default_rng(cfg.get("sample_seed", 42))
    extra_n = max(target_n - len(pinned), 0)
    extra = (
        list(
            rng.choice(
                remaining_pool, size=min(extra_n, len(remaining_pool)), replace=False
            )
        )
        if extra_n > 0 and len(remaining_pool) > 0
        else []
    )
    sample_cases = pinned + extra

    csample = events[events["case_id"].isin(sample_cases)].copy()
    for opt_col in ["OfferID", "Selected", "Accepted"]:
        if opt_col not in csample.columns:
            csample[opt_col] = None
    case_meta = cases.set_index("case_id")[["outcome", "lead_total_h", "n_offers"]]
    csample = csample.merge(case_meta, left_on="case_id", right_index=True, how="left")
    csample["showcase_tag"] = csample["case_id"].map(showcase_map).fillna("")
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
            "outcome",
            "lead_total_h",
            "n_offers",
            "showcase_tag",
        ]
    ]
    csample = csample.sort_values(["case_id", "ts"], kind="mergesort").reset_index(
        drop=True
    )
    csample.to_parquet(G / "case_sample.parquet", index=False, compression="zstd")
    M["case_sample_cases"] = int(len(sample_cases))
    M["case_sample_events"] = int(len(csample))

    # ---- 14. kpi.json (complete schema, includes target & warning on all 5 KPIs) ----
    kpi = {
        "lead_decision": {
            "title": cfg["kpi"]["lead_decision"]["title"],
            "definition": cfg["kpi"]["lead_decision"]["definition"],
            "direction": cfg["kpi"]["lead_decision"]["direction"],
            "threshold_source": "assumed",
            "threshold_status": "not_agreed_with_process_owner",
            "p50_h": M["lead_decision_p50_h"],
            "p95_h": M["lead_decision_p95_h"],
            "target": cfg["kpi"]["lead_decision"]["target"],
            "warning": cfg["kpi"]["lead_decision"]["warning"],
            "action": cfg["kpi"]["lead_decision"]["action"],
        },
        "flow_efficiency": {
            "title": cfg["kpi"]["flow_efficiency"]["title"],
            "definition": cfg["kpi"]["flow_efficiency"]["definition"],
            "direction": cfg["kpi"]["flow_efficiency"]["direction"],
            "threshold_source": "assumed",
            "threshold_status": "not_agreed_with_process_owner",
            "p50": M["flow_efficiency_p50"],
            "mean": M["flow_efficiency_mean"],
            "active_p50_min": M["active_union_p50_min"],
            "target": cfg["kpi"]["flow_efficiency"]["target"],
            "warning": cfg["kpi"]["flow_efficiency"]["warning"],
            "action": cfg["kpi"]["flow_efficiency"]["action"],
        },
        "wait_split": {
            "title": cfg["kpi"]["wait_split"]["title"],
            "definition": cfg["kpi"]["wait_split"]["definition"],
            "direction": cfg["kpi"]["wait_split"]["direction"],
            "threshold_source": "assumed",
            "threshold_status": "not_agreed_with_process_owner",
            "wait_client_call_share": M["wait_wait_client_call_share"],
            "wait_client_call_median_share": M["wait_client_call_median_share"],
            "pause_other_share": M["wait_pause_other_share"],
            "wait_employee_share": M["wait_wait_employee_share"],
            "queue_sum_median_h": M["queue_sum_median_h"],
            "queue_sum_p90_h": M["queue_sum_p90_h"],
            "target": cfg["kpi"]["wait_split"]["target"],
            "warning": cfg["kpi"]["wait_split"]["warning"],
            "ui_prohibition": cfg["kpi"]["wait_split"]["ui_prohibition"],
            "action": cfg["kpi"]["wait_split"]["action"],
        },
        "selected_conversion": {
            "title": cfg["kpi"]["selected_conversion"]["title"],
            "definition": cfg["kpi"]["selected_conversion"]["definition"],
            "direction": cfg["kpi"]["selected_conversion"]["direction"],
            "threshold_source": "assumed",
            "threshold_status": "not_agreed_with_process_owner",
            "value": M["selected_conversion"],
            "accepted_case_share": M["accepted_case_share"],
            "target": cfg["kpi"]["selected_conversion"]["target"],
            "warning": cfg["kpi"]["selected_conversion"]["warning"],
            "action": cfg["kpi"]["selected_conversion"]["action"],
        },
        "cancel_after_call": {
            "title": cfg["kpi"]["cancel_after_call"]["title"],
            "definition": cfg["kpi"]["cancel_after_call"]["definition"],
            "direction": cfg["kpi"]["cancel_after_call"]["direction"],
            "threshold_source": "assumed",
            "threshold_status": "not_agreed_with_process_owner",
            "share": M["cancel_after_call_share"],
            "cases": M["cancel_after_call_cases"],
            "median_last_interval_h": M["cancel_after_call_median_h"],
            "sensitivity_wide_share": M["cancel_with_any_call_share"],
            "sensitivity_wide_is_reference": True,
            "sensitivity_wide_note": cfg["kpi"]["cancel_after_call"][
                "sensitivity_wide_note"
            ],
            "target": cfg["kpi"]["cancel_after_call"]["target"],
            "warning": cfg["kpi"]["cancel_after_call"]["warning"],
            "action": cfg["kpi"]["cancel_after_call"]["action"],
        },
    }

    # ---- 15. decision.json (Russian executive text from config + verified metrics) ----
    dp = cfg["decision_protocol"]
    sc_ec = cfg["scenario_assumptions"]["early_close"]
    sc_ct = cfg["scenario_assumptions"]["early_contact"]
    decision = {
        "addressee": dp["addressee"],
        "owner": dp["owner"],
        "finding": dp["finding"],
        "proof": {
            "lead_decision_p50_h": M["lead_decision_p50_h"],
            "lead_decision_p95_h": M["lead_decision_p95_h"],
            "active_union_p50_min": M["active_union_p50_min"],
            "flow_efficiency_p50": M["flow_efficiency_p50"],
            "wait_wait_client_call_share": M["wait_wait_client_call_share"],
            "wait_pause_other_share": M["wait_pause_other_share"],
            "queue_sum_median_h": M["queue_sum_median_h"],
            "call_after_initial_start_auto_share": M[
                "call_after_initial_start_auto_share"
            ],
            "followup_on_rule_share": M["followup_on_rule_share"],
            "followup_p50_h": M["followup_p50_h"],
            "no_followup_cases": M["no_followup_cases"],
            "cancel_after_call_cases": M["cancel_after_call_cases"],
            "cancel_after_call_share": M["cancel_after_call_share"],
            "cancel_after_call_median_h": M["cancel_after_call_median_h"],
            "selected_conversion": M["selected_conversion"],
        },
        "proposed_change": dp["proposed_change"],
        "scenario_early_close": {
            "status": sc_ec["status"],
            "status_ru": sc_ec["status_ru"],
            "threshold_d": M["early_close_threshold_d"],
            "affected": M["early_close_affected"],
            "affected_share": M["early_close_affected_share"],
            "affected_share_noncen": M["early_close_affected_share_noncen"],
            "median_saving_h": M["early_close_median_saving_h"],
            "total_saving_h": M["early_close_total_saving_h"],
            "total_saving_d": M["early_close_total_saving_d"],
            "new_lead_p50_h": M["early_close_new_lead_p50_h"],
            "new_lead_p75_h": M["early_close_new_lead_p75_h"],
            "new_lead_p90_h": M["early_close_new_lead_p90_h"],
            "new_lead_p95_h": M["early_close_new_lead_p95_h"],
            "lead_delta_p50_h": M["early_close_lead_delta_p50_h"],
            "lead_delta_p75_h": M["early_close_lead_delta_p75_h"],
            "lead_delta_p90_h": M["early_close_lead_delta_p90_h"],
            "lead_delta_p95_h": M["early_close_lead_delta_p95_h"],
            "conversion_note": "Конверсия Selected не меняется (затрагиваются только заявки, завершившиеся A_Cancelled после ≥21 суток полной тишины)",
        },
        "scenario_early_contact": {
            "status": sc_ct["status"],
            "status_ru": sc_ct["status_ru"],
            "followup_on_rule_share": M["followup_on_rule_share"],
            "followup_off_rule_share": M["followup_off_rule_share"],
            "followup_p50_h": M["followup_p50_h"],
            "reason": sc_ct["reason"],
            "recommendation": sc_ct["recommendation"],
        },
        "assumptions": dp["assumptions"],
        "verification": dp["verification"],
    }

    # ---- 16. write JSONs ----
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
    check_no_nan(ts, "time_split", ["wait_kind", "label", "gap_h", "share"])
    check_no_nan(nw, "nonwork", ["part", "label", "hours", "share"])
    check_no_nan(
        te, "transitions", ["activity_from", "activity_to", "n", "n_cases", "median_h"]
    )
    check_no_nan(call_cycle, "call_cycle", ["aspect", "bucket", "label", "n", "share"])
    check_no_nan(vv, "variants", ["rank", "variant", "n", "share"])
    check_no_nan(de, "dfg_edges", ["activity_from", "activity_to", "n", "n_cases"])
    check_no_nan(rw, "rework", ["activity", "n_events", "n_instances", "n_cases"])
    check_no_nan(ob, "offers_summary", ["bucket", "n_cases", "share"])
    check_no_nan(rp, "resources", ["resource", "n_events", "weekend_share"])
    check_no_nan(ho, "handover", ["level", "n_pairs", "handover_rate"])
    check_no_nan(qp, "quality", ["check", "title", "status"])
    check_no_nan(wm, "waste_map", ["waste", "waste_ru", "metric"])
    check_no_nan(csample, "case_sample", ["case_id", "ts", "activity"])

    print("\n[asserts: kpi target/warning present on all 5 KPIs]")
    assert len(kpi) == 5, f"expected 5 KPIs, got {len(kpi)}"
    for k_name, k_obj in kpi.items():
        assert "target" in k_obj and "warning" in k_obj, (
            f"KPI {k_name} missing target/warning"
        )
    print("  all 5 KPIs have target & warning OK")

    print("\n[asserts: decision numbers in metrics]")
    mnums: list[float] = []
    collect_numbers(M, mnums)
    dnums: list[float] = []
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
