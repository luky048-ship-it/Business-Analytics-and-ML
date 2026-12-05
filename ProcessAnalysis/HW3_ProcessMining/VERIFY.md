# VERIFY.md — каждый фрагмент читает только events.parquet

Путь: `ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet`. Все фрагменты
самодостаточные (pandas, 5–15 строк). Ожидаемые числа = gold.

## 1. Контракт: объёмы

Определение: размер и зерно журнала в одном предложении.

```python
import pandas as pd
df = pd.read_parquet("ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet")
print(df.shape, df.case_id.nunique(), df.activity.nunique(), df.resource.nunique())
```

Ожидается `(1202267, 19) 31509 26 149`. Трактовка: база для всего; типичная
ошибка — считать строки кейсами.

## 2. Исходы и цензура

Определение: доля кейсов с терминальным состоянием; остаток — цензура.

```python
import pandas as pd
df = pd.read_parquet("ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet")
term = ["A_Pending", "A_Cancelled", "A_Denied"]
pres = df[df.activity.isin(term)].groupby("case_id")["activity"].agg(set)
print({a: int(pres.map(lambda s, a=a: a in s).sum()) for a in term})
print("censored:", df.case_id.nunique() - len(pres))
```

Ожидается `17228/10431/3752`, цензура 98. Ошибка: считать события вместо кейсов
(A_Denied событий 3753 из-за дубля `Application_1116429997`).

## 3. Офферы 42995, max 10

```python
import pandas as pd
df = pd.read_parquet("ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet")
o = df[df.activity == "O_Create Offer"]
print(len(o), int(o.groupby("case_id").size().max()))
print("OfferID null:", int(o["OfferID"].isna().sum()))
```

Ожидается `42995 10`, null 42995. Ошибка: OfferID искать не на создании.

## 4. lead_decision p50/p95

Определение: первое событие → первое терминальное, только нецензурированные.

```python
import pandas as pd
df = pd.read_parquet("ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet")
term = ["A_Pending", "A_Cancelled", "A_Denied"]
t0 = df.groupby("case_id")["ts"].min()
tdec = df[df.activity.isin(term)].groupby("case_id")["ts"].min()
ld = ((tdec - t0).dt.total_seconds() / 3600).dropna()
print(round(float(ld.median()), 1), round(float(ld.quantile(0.95)), 1))
```

Ожидается `457.6 1013.7` ч (19.07/42.24 сут). Ошибка: часы подписать сутками;
цензуру включить в медиану.

## 5. time_to_offer (первый O_Sent*)

```python
import pandas as pd
df = pd.read_parquet("ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet")
term = ["A_Pending", "A_Cancelled", "A_Denied"]
t0 = df.groupby("case_id")["ts"].min()
tdec = df[df.activity.isin(term)].groupby("case_id")["ts"].min()
sent = df[df.activity.str.startswith("O_Sent", na=False)].groupby("case_id")["ts"].min()
tto = ((sent - t0).dt.total_seconds() / 3600).loc[tdec.index]
print(round(float(tto.median()), 2))
```

Ожидается `22.29` ч (0.929 сут). Ошибка: путать с `O_Create Offer` (22.10 ч).

## 6. Конверсия Selected 0.6909; Accepted отдельно

```python
import pandas as pd
df = pd.read_parquet("ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet")
o = df[df.activity == "O_Create Offer"]
sel = o["Selected"].isin([True, "True"])
acc = o["Accepted"].isin([True, "True"])
print(round(float(sel.groupby(o["case_id"]).any().mean()), 4))
print(round(float(acc.groupby(o["case_id"]).any().mean()), 4))
```

Ожидается `0.6909` и `0.7304`. Ошибка: `notna()` даёт ложные 100%; смешивать
per-offer (0.5063/0.7009) с per-case.

## 7. Строгий переход к отмене 8539 / 640.9 ч

```python
import pandas as pd
df = pd.read_parquet("ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet")
e = df.sort_values(["case_id", "ts"]).copy()
e["nxt"] = e.groupby("case_id")["activity"].shift(-1)
e["nts"] = e.groupby("case_id")["ts"].shift(-1)
s = e[(e.activity == "W_Call after offers") & (e.nxt == "A_Cancelled")].copy()
s["h"] = (s.nts - s.ts).dt.total_seconds() / 3600
print(len(s), s.case_id.nunique(), round(float(s.h.median()), 1))
```

Ожидается `8539 8539 640.9`. Ошибка: сравнивать с sojourn 239.1 ч (другая выборка).

## 8. E1 0.7257 vs наивный 0.1818

```python
import pandas as pd
df = pd.read_parquet("ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet")
w = df[(df.EventOrigin == "Workflow") & (df["lifecycle:transition"].isin(["start", "resume"]))]
w = w[~w.resource.isin(["User_1"])].sort_values(["case_id", "ts"]).copy()
w["pr"] = w.groupby("case_id")["resource"].shift()
m = w["pr"].notna()
print(round(float((w.loc[m, "resource"] != w.loc[m, "pr"]).mean()), 4), int(m.sum()))
```

Ожидается `0.7257 223887`. Наивный — те же 2 строки без фильтра lifecycle.

## 9. Нерабочее окно 70.44% (точное пересечение; флаг даёт приближение)

```python
import pandas as pd
df = pd.read_parquet("ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet")
ams = df.ts.dt.tz_convert("Europe/Amsterdam")
night = (ams.dt.hour < 8) | (ams.dt.hour >= 18) | (ams.dt.dayofweek >= 5)
print("флаг-приближение:", round(float(night.mean()), 4))
print("точное (пайплайн): 0.7044 — пересечение интервалов, не флаг часа")
```

Трактовка: флаг завышает/занижает на границах; источник истины — интервалы.

## 10. Варианты 15930, топ-20 19.6%

```python
import pandas as pd
df = pd.read_parquet("ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet")
v = df.sort_values(["case_id", "ts"]).groupby("case_id")["activity"].agg(tuple)
vc = v.value_counts()
print(len(vc), round(float(vc.head(20).sum() / len(v)), 4))
```

Ожидается `15930 0.1959`. Ошибка: топ-1 (~3%) трактовать как несоответствие.

## 5 кейсов для ручного разбора

- Быстрый: `Application_968189026` — 10 событий, 0.056 ч, A_Denied (мгновенный отказ).
- Переделка: `Application_561182430` — 147 событий, W_Validate 9 экземпляров, A_Pending.
- ate_abort: `Application_1000086665` — W_Complete ate_abort, затем A_Cancelled (782.8 ч).
- Мультиоффер: `Application_287203067` — 10 офферов (максимум), 134 события.
- Цензурированный: `Application_1259391556` — 61 событие, 2348.1 ч, без терминального.
