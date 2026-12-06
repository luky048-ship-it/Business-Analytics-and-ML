"""03_cases: build offers and cases from events + silver instances/segments/intervals."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import numpy as np
import pandas as pd

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
common = importlib.import_module("00_common")


def is_true_value(s: pd.Series, true_values: list) -> pd.Series:
    return s.isin(true_values)


def build_offers(events: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    act = cfg["activities"]
    offer_create = act["offer_create"]
    gap_h = cfg["offer_conversation_gap_h"]
    modes = cfg["offers"]["modes"]

    o = events[events["activity"] == offer_create].copy()
    o = o.sort_values(["case_id", "ts"], kind="mergesort").reset_index(drop=True)
    o["offer_no"] = o.groupby("case_id", sort=False).cumcount() + 1
    o["t_prev"] = o.groupby("case_id", sort=False)["ts"].shift()
    o["gap_h"] = (o["ts"] - o["t_prev"]).dt.total_seconds() / 3600.0
    o["mode"] = modes["first"]
    o.loc[(o["offer_no"] > 1) & (o["gap_h"] <= gap_h), "mode"] = modes["rapid_repeat"]
    o.loc[(o["offer_no"] > 1) & (o["gap_h"] > gap_h), "mode"] = modes["delayed_repeat"]

    ret = events[events["activity"] == act["offer_returned"]][["case_id", "ts"]].rename(
        columns={"ts": "t_ret"}
    )
    ret = ret.sort_values(["case_id", "t_ret"], kind="mergesort")
    # for each offer: any O_Returned in (prev_offer_ts or -inf, offer_ts)
    # merge_asof per case is expensive; use searchsorted per case via groupby
    ret_by_case = {
        k: v["t_ret"].reset_index(drop=True)
        for k, v in ret.groupby("case_id", sort=False)
    }

    def preceded(case_id: str, t_prev, ts) -> bool:
        arr = ret_by_case.get(case_id)
        if arr is None or len(arr) == 0:
            return False
        if pd.isna(t_prev):
            return bool((arr < ts).any())
        return bool(((arr > t_prev) & (arr < ts)).any())

    o["preceded_by_return"] = [
        preceded(c, p, t) for c, p, t in zip(o["case_id"], o["t_prev"], o["ts"])
    ]
    # attributes live only on O_Create Offer rows (graceful fallback for 5-col logs)
    sel_vals = cfg["offers"]["selected_true_values"]
    acc_vals = cfg["offers"]["accepted_true_values"]
    o["Selected_bool"] = (
        is_true_value(o["Selected"], sel_vals)
        if "Selected" in o.columns
        else pd.Series(False, index=o.index)
    )
    o["Accepted_bool"] = (
        is_true_value(o["Accepted"], acc_vals)
        if "Accepted" in o.columns
        else pd.Series(False, index=o.index)
    )
    offered_amt = (
        pd.to_numeric(o["OfferedAmount"], errors="coerce")
        if "OfferedAmount" in o.columns
        else pd.Series(np.nan, index=o.index, dtype="float64")
    )
    credit_score = (
        pd.to_numeric(o["CreditScore"], errors="coerce")
        if "CreditScore" in o.columns
        else pd.Series(0.0, index=o.index, dtype="float64")
    )

    out = pd.DataFrame(
        {
            "case_id": o["case_id"],
            "offer_no": o["offer_no"].astype("int64"),
            "t_create": o["ts"],
            "gap_h": o["gap_h"],
            "mode": o["mode"],
            "preceded_by_return": o["preceded_by_return"].astype(bool),
            "OfferedAmount": offered_amt,
            "Selected": o["Selected_bool"],
            "Accepted": o["Accepted_bool"],
            "CreditScore": credit_score,
        }
    )
    out["CreditScore_missing"] = out["CreditScore"].eq(
        cfg["offers"]["credit_score_skip_value"]
    )
    return out.sort_values(["case_id", "offer_no"], kind="mergesort").reset_index(
        drop=True
    )


def build_cases(
    events: pd.DataFrame,
    inst: pd.DataFrame,
    seg: pd.DataFrame,
    intervals: pd.DataFrame,
    offers: pd.DataFrame,
    cfg: dict,
) -> pd.DataFrame:
    g = events.groupby("case_id", sort=True)["ts"]
    t0 = g.min().rename("t0")
    t_last = g.max().rename("t_last")
    term = events[events["activity"].isin(cfg["terminal_states"])].copy()
    term = term.sort_values(["case_id", "ts"], kind="mergesort")
    t_dec = term.groupby("case_id", sort=True)["ts"].min().rename("t_decision")
    outcome = term.groupby("case_id", sort=True)["activity"].first().rename("outcome")
    cases = pd.concat([t0, t_last, t_dec, outcome], axis=1).reset_index()
    cases["censored"] = cases["t_decision"].isna()
    cases["outcome"] = cases["outcome"].fillna("censored")

    act = cfg["activities"]
    sent_prefix = act["offer_sent_prefix"]
    sent = events[events["activity"].str.startswith(sent_prefix, na=False)]
    t_sent = sent.groupby("case_id", sort=True)["ts"].min().rename("t_first_offer")
    t_created = (
        offers.groupby("case_id", sort=True)["t_create"]
        .min()
        .rename("t_first_offer_created")
    )
    cases = cases.merge(t_sent, on="case_id", how="left", validate="one_to_one")
    cases = cases.merge(t_created, on="case_id", how="left", validate="one_to_one")

    cases["lead_decision_h"] = (
        cases["t_decision"] - cases["t0"]
    ).dt.total_seconds() / 3600.0
    cases["lead_total_h"] = (cases["t_last"] - cases["t0"]).dt.total_seconds() / 3600.0
    cases["time_to_offer_h"] = (
        cases["t_first_offer"] - cases["t0"]
    ).dt.total_seconds() / 3600.0
    cases["time_to_offer_created_h"] = (
        cases["t_first_offer_created"] - cases["t0"]
    ).dt.total_seconds() / 3600.0

    # active union (human segments, clipped at decision)
    union = common.union_active_seconds(
        seg, cases[["case_id", "t_decision", "censored"]]
    )
    cases = cases.merge(
        union.rename("active_s"), on="case_id", how="left", validate="one_to_one"
    )
    cases["active_s"] = cases["active_s"].fillna(0.0)

    # queue sum per case (overlapping measure from instances)
    q = (
        inst.groupby("case_id", sort=False)["queue_s"]
        .sum(min_count=1)
        .rename("queue_s")
    )
    cases = cases.merge(q, on="case_id", how="left", validate="one_to_one")
    cases["queue_s"] = cases["queue_s"].fillna(0.0)

    # interval sums by wait_kind
    piv = (
        intervals.groupby(["case_id", "wait_kind"], sort=False)["gap_s"]
        .sum()
        .unstack(fill_value=0.0)
    )
    for k in cfg["wait_kind"]["values"]:
        if k not in piv.columns:
            piv[k] = 0.0
    cases = cases.merge(
        piv["wait_employee"].rename("wait_employee_s"),
        on="case_id",
        how="left",
        validate="one_to_one",
    )
    cases = cases.merge(
        piv["wait_client_call"].rename("wait_client_s"),
        on="case_id",
        how="left",
        validate="one_to_one",
    )
    cases[["wait_employee_s", "wait_client_s"]] = cases[
        ["wait_employee_s", "wait_client_s"]
    ].fillna(0.0)

    n_off = offers.groupby("case_id", sort=True).size().rename("n_offers")
    cases = cases.merge(n_off, on="case_id", how="left", validate="one_to_one")
    cases["n_offers"] = cases["n_offers"].fillna(0).astype("int64")

    n_inst = inst.groupby("case_id", sort=True).size().rename("n_instances")
    cases = cases.merge(n_inst, on="case_id", how="left", validate="one_to_one")
    cases["n_instances"] = cases["n_instances"].fillna(0).astype("int64")

    sys_res = set(cfg["system_resources"])
    human = events[~events["resource"].isin(sys_res)]
    n_res = (
        human.groupby("case_id", sort=True)["resource"].nunique().rename("n_resources")
    )
    cases = cases.merge(n_res, on="case_id", how="left", validate="one_to_one")
    cases["n_resources"] = cases["n_resources"].fillna(0).astype("int64")

    cases["flow_efficiency"] = cases["active_s"] / (cases["lead_decision_h"] * 3600.0)
    cases.loc[cases["censored"], "flow_efficiency"] = np.nan

    # case attributes: first non-null per case (optional in 5-column logs)
    for src, dst in [
        ("case:LoanGoal", "LoanGoal"),
        ("case:ApplicationType", "ApplicationType"),
        ("case:RequestedAmount", "RequestedAmount"),
    ]:
        if src in events.columns:
            v = events.groupby("case_id", sort=True)[src].first().rename(dst)
            cases = cases.merge(v, on="case_id", how="left", validate="one_to_one")
        else:
            cases[dst] = np.nan

    cols = [
        "case_id",
        "t0",
        "t_decision",
        "t_first_offer",
        "t_first_offer_created",
        "t_last",
        "outcome",
        "censored",
        "lead_decision_h",
        "lead_total_h",
        "time_to_offer_h",
        "time_to_offer_created_h",
        "active_s",
        "queue_s",
        "wait_employee_s",
        "wait_client_s",
        "n_offers",
        "n_instances",
        "n_resources",
        "flow_efficiency",
        "LoanGoal",
        "ApplicationType",
        "RequestedAmount",
    ]
    return cases.sort_values("case_id", kind="mergesort").reset_index(drop=True)[cols]


def main() -> None:
    cfg = common.load_config()
    common.ensure_dirs()
    print("=" * 78)
    print("03_cases: offers, cases")
    print("=" * 78)

    events = common.read_events(cfg)
    inst = pd.read_parquet(common.SILVER / "instances.parquet")
    seg = pd.read_parquet(common.SILVER / "segments.parquet")
    intervals = pd.read_parquet(common.SILVER / "intervals.parquet")
    print(
        f"events: {len(events):,} | inst: {len(inst):,} | seg: {len(seg):,} | intervals: {len(intervals):,}"
    )

    print("\n[offers]")
    offers = build_offers(events, cfg)
    print(f"rows: {len(offers):,}; cases with offers: {offers['case_id'].nunique():,}")
    print("max offers per case:", int(offers.groupby("case_id").size().max()))
    print("mode:", offers["mode"].value_counts().to_dict())
    print(
        "preceded_by_return share:",
        round(float(offers["preceded_by_return"].mean()), 4),
    )
    print("CreditScore==0 share:", round(float(offers["CreditScore"].eq(0).mean()), 4))
    print("OfferedAmount null:", int(offers["OfferedAmount"].isna().sum()))

    print("\n[cases]")
    cases = build_cases(events, inst, seg, intervals, offers, cfg)
    print(f"rows: {len(cases):,}; censored: {int(cases['censored'].sum()):,}")

    print("\n[outcomes]")
    print(cases["outcome"].value_counts().to_string())

    print("\n[censorship hours/days]")
    cens = cases[cases["censored"]]
    print(f"n: {len(cens)}")
    for q in [0.5, 0.9, 1.0]:
        h = (cens["t_last"] - cens["t0"]).dt.total_seconds().div(3600).quantile(q)
        label = {0.5: "p50", 0.9: "p90", 1.0: "max"}[q]
        print(f"  {label}: {h:.1f} h = {h / 24:.1f} d")

    nonc = cases[~cases["censored"]]
    print("\n[lead_decision noncensored]")
    for q, name in [(0.5, "p50"), (0.95, "p95")]:
        h = nonc["lead_decision_h"].quantile(q)
        print(f"  {name}: {h:.1f} h = {h / 24:.2f} d")
    h = nonc["time_to_offer_h"].median()
    print(f"time_to_offer p50: {h:.2f} h = {h / 24:.3f} d")
    h = nonc["time_to_offer_created_h"].median()
    print(f"time_to_offer_created p50: {h:.2f} h = {h / 24:.3f} d")

    print("\n[conversion Selected case-level]")
    sel = offers.groupby("case_id")["Selected"].any()
    print(
        f"cases with Selected: {int(sel.sum()):,} / {len(sel):,} = {float(sel.mean()):.4f}"
    )
    acc = offers.groupby("case_id")["Accepted"].any()
    print(
        f"cases with Accepted: {int(acc.sum()):,} / {len(acc):,} = {float(acc.mean()):.4f}"
    )
    cnt = offers.groupby("case_id").size().rename("n")
    tmp = pd.concat([cnt, sel.rename("sel"), acc.rename("acc")], axis=1)
    print("per-offer Selected share:", round(float(offers["Selected"].mean()), 4))
    print("per-offer Accepted share:", round(float(offers["Accepted"].mean()), 4))
    print(
        "max Selected per case:",
        int(offers.groupby("case_id")["Selected"].sum().max()),
        "| cases >1:",
        int((offers.groupby("case_id")["Selected"].sum() > 1).sum()),
    )
    tmp["bucket"] = tmp["n"].clip(upper=3).map({1: "1", 2: "2", 3: "3+"})
    print(
        tmp.groupby("bucket")
        .agg(cases=("n", "size"), sel=("sel", "mean"), acc=("acc", "mean"))
        .round(4)
        .to_string()
    )

    # asserts
    print("\n[asserts]")
    enforce = cfg.get("contract", {}).get("enforce", False)
    if enforce:
        exp_off = cfg["contract"]["offer_create_events"]
        exp_cases = cfg["contract"]["n_cases"]
        assert len(offers) == exp_off, f"offers {len(offers)} != {exp_off}"
    else:
        exp_cases = len(cases)
    term = cases[~cases["censored"]].groupby("outcome").size()
    assert int(term.sum()) + int(cases["censored"].sum()) == exp_cases
    assert set(term.index) <= set(cfg["terminal_states"])
    assert (cases["lead_decision_h"].dropna() >= 0).all()
    assert (cases["lead_total_h"] >= 0).all()
    print(f"  offers == {len(offers):,}: OK")
    print(f"  terminal + censored == {exp_cases:,}: OK")
    print("  outcomes:", term.to_dict())
    print("  lead times >= 0: OK")

    print("\n[write]")
    for name, frame in [("offers", offers), ("cases", cases)]:
        path = common.SILVER / f"{name}.parquet"
        frame.to_parquet(path, index=False, compression="zstd")
        print(
            f"  {path.name}: {len(frame):,} rows, {path.stat().st_size / 1024 / 1024:.2f} MB"
        )
    print("\nDONE 03_cases")


if __name__ == "__main__":
    main()
