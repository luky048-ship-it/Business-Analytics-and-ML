# ProcessAnalysis/hw3/scripts/01_prepare.py
from pathlib import Path
import pandas as pd
import pm4py

HW3 = Path(__file__).resolve().parents[1]
SRC = HW3.parent / "data" / "BPI Challenge 2017.xes"
OUT = HW3 / "artifacts"
OUT.mkdir(exist_ok=True)

df = pm4py.read_xes(str(SRC))
if not isinstance(df, pd.DataFrame):
    df = pm4py.convert_to_dataframe(df)

df = df.rename(
    columns={
        "case:concept:name": "case_id",
        "concept:name": "activity",
        "time:timestamp": "ts",
        "org:resource": "resource",
    }
)
df["ts"] = pd.to_datetime(df["ts"], utc=True)
df = df.sort_values(["case_id", "ts"], kind="mergesort")
df.to_parquet(OUT / "events.parquet", index=False)

# контроль целостности: ожидаем 1 202 267 событий и 31 509 заявок
print("events:", len(df), "cases:", df.case_id.nunique())

g = df.groupby("case_id")["ts"]
dur_h = (g.max() - g.min()).dt.total_seconds() / 3600
print("duration p50/p95, h:", dur_h.median().round(1), dur_h.quantile(0.95).round(1))

val = (
    df[
        (df.activity == "W_Validate application")
        & (df["lifecycle:transition"] == "schedule")
    ]
    .groupby("case_id")
    .size()
)
print("переделки:", round((val > 1).mean(), 3))

auto = df.resource.eq("User_1").mean()
print("доля событий системного пользователя:", round(auto, 3))
