# VERIFY.md — независимая ручная проверка чисел по `events.parquet`

Каждый фрагмент ниже самодостаточен (5–15 строк `pandas`), читает **только** `ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet`, не зависит от слоя `silver` и воспроизводит точные значения из `artifacts/gold/metrics.json` и дашборда.

---

## 1. Входной контракт: объём, зерно и `User_1`

- **Определение:** базовые размерности журнала и доля системного ресурса `User_1`.

```python
import pandas as pd
df = pd.read_parquet("ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet")
u1 = df["resource"].eq("User_1")
print(df.shape, df["case_id"].nunique(), df["activity"].nunique(), df["resource"].nunique())
print("User_1:", int(u1.sum()), round(float(u1.mean()), 4))
```

- **Ожидаемое число:** `(1202267, 19) 31509 26 149` и `User_1: 148404 0.1234`.
- **Как трактовать и типичная ошибка:** строка — это событие, а не заявка; удалять строки `User_1` из журнала нельзя (потеряется 12.34% статусных переходов), их нужно помечать флагом `is_system`.

---

## 2. Терминальные исходы и правая цензура (в часах и сутках)

- **Определение:** распределение заявок по первому терминальному событию и длительность 98 безрешённых заявок.

```python
import pandas as pd
df = pd.read_parquet("ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet").sort_values(["case_id", "ts"])
term = ["A_Pending", "A_Cancelled", "A_Denied"]
out = df[df["activity"].isin(term)].groupby("case_id")["activity"].first()
dur_h = (df.groupby("case_id")["ts"].max() - df.groupby("case_id")["ts"].min()).dt.total_seconds() / 3600
cens_h = dur_h.loc[~dur_h.index.isin(out.index)]
print(out.value_counts().to_dict(), "censored:", len(cens_h))
print("censored p50/max h:", round(float(cens_h.median()), 1), round(float(cens_h.max()), 1),
      "| days:", round(float(cens_h.median() / 24), 1), round(float(cens_h.max() / 24), 1))
```

- **Ожидаемое число:** `{'A_Pending': 17228, 'A_Cancelled': 10431, 'A_Denied': 3752} censored: 98` и `648.0 2348.1 | days: 27.0 97.8`.
- **Как трактовать и типичная ошибка:** 1) считать события вместо кейсов (`A_Denied` имеет `3 753` события на `3 752` кейса из-за дубля в `Application_1116429997`); 2) подписать часы (`648.0`) сутками — максимум всего лога равен `286.1` суток (`6 865.7 ч`).

---

## 3. Офферы: объём, максимум на заявку и пустой `OfferID`

- **Определение:** число событий создания оффера `O_Create Offer` и максимум офферов на один кейс.

```python
import pandas as pd
df = pd.read_parquet("ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet")
o = df[df["activity"].eq("O_Create Offer")]
print("offers:", len(o), "max_per_case:", int(o.groupby("case_id").size().max()),
      "OfferID_null:", int(o["OfferID"].isna().sum()),
      "CreditScore_zero:", round(float(o["CreditScore"].eq(0).mean()), 4))
```

- **Ожидаемое число:** `offers: 42995 max_per_case: 10 OfferID_null: 42995 CreditScore_zero: 0.6451`.
- **Как трактовать и типичная ошибка:** максимум офферов равен `10` (а не `30`); `OfferID` на `O_Create Offer` всегда `NaN`, а `CreditScore == 0` у `64.51%` офферов кодирует пропуск.

---

## 4. Основная метрика времени: `lead_decision` p50 / p95

- **Определение:** время от первого события заявки до первого терминального статуса по нецензурированным кейсам.

```python
import pandas as pd
df = pd.read_parquet("ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet")
t0 = df.groupby("case_id")["ts"].min()
tdec = df[df["activity"].isin(["A_Pending", "A_Cancelled", "A_Denied"])].groupby("case_id")["ts"].min()
ld_h = ((tdec - t0).dt.total_seconds() / 3600).dropna()
print("hours:", round(float(ld_h.median()), 2), round(float(ld_h.quantile(0.95)), 2),
      "| days:", round(float(ld_h.median() / 24), 2), round(float(ld_h.quantile(0.95) / 24), 2))
```

- **Ожидаемое число:** `hours: 457.62 1013.73 | days: 19.07 42.24` (среднее `524.35 ч = 21.85 сут`).
- **Как трактовать и типичная ошибка:** включать `A_Accepted` в терминальные состояния (он есть в `100%` заявок в начале процесса) или смешивать медиану `19.1 сут` со средним ориентиром KPMG `~22 сут`.

---

## 5. Скорость выпуска оффера: `time_to_offer` (`O_Sent*` против `O_Create Offer`)

- **Определение:** время от старта заявки до первой отправки оффера клиенту `O_Sent*` на нецензурированных кейсах.

```python
import pandas as pd
df = pd.read_parquet("ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet")
t0 = df.groupby("case_id")["ts"].min()
nonc = df[df["activity"].isin(["A_Pending", "A_Cancelled", "A_Denied"])]["case_id"].unique()
sent = df[df["activity"].str.startswith("O_Sent", na=False)].groupby("case_id")["ts"].min()
creat = df[df["activity"].eq("O_Create Offer")].groupby("case_id")["ts"].min()
print("O_Sent p50 h/d:", round(float(((sent - t0).dt.total_seconds() / 3600).reindex(nonc).median()), 2),
      round(float(((sent - t0).dt.total_seconds() / 86400).reindex(nonc).median()), 3))
print("O_Create p50 h/d:", round(float(((creat - t0).dt.total_seconds() / 3600).reindex(nonc).median()), 2),
      round(float(((creat - t0).dt.total_seconds() / 86400).reindex(nonc).median()), 3))
```

- **Ожидаемое число:** `O_Sent p50 h/d: 22.29 0.929` и `O_Create p50 h/d: 22.10 0.921`.
- **Как трактовать и типичная ошибка:** разница между созданием и отправкой оффера — около 11 минут; внешний ориентир `0.92 сут` относится к созданию оффера.

---

## 6. Эффективность потока: `flow_efficiency` (объединение интервалов `active_s`)

- **Определение:** отношение объединённого человеческого активного времени (`start`/`resume` до `t_decision`) к `lead_decision` по нецензурированным заявкам.

```python
import pandas as pd
df = pd.read_parquet("ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet")
t0 = df.groupby("case_id")["ts"].min()
tdec = df[df["activity"].isin(["A_Pending", "A_Cancelled", "A_Denied"])].groupby("case_id")["ts"].min()
w = df[df["EventOrigin"].eq("Workflow")].sort_values(["case_id", "activity", "ts"]).copy()
w["inst"] = w["lifecycle:transition"].eq("schedule").groupby([w["case_id"], w["activity"]]).cumsum()
w["t_end"] = w.groupby(["case_id", "activity", "inst"])["ts"].shift(-1).fillna(w["ts"])
s = w[w["lifecycle:transition"].isin(["start", "resume"]) & w["resource"].ne("User_1")].join(tdec.rename("tdec"), on="case_id")
s = s[s["tdec"].notna()].assign(t_end=lambda d: d[["t_end", "tdec"]].min(axis=1))
s = s[s["ts"] < s["t_end"]].sort_values(["case_id", "ts", "t_end"])
s["grp"] = (s["ts"] > s.groupby("case_id")["t_end"].cummax().shift()).groupby(s["case_id"]).cumsum()
act_s = s.groupby(["case_id", "grp"]).agg(a=("ts", "min"), b=("t_end", "max")).eval("(b - a).dt.total_seconds()").groupby("case_id").sum()
fe = act_s.reindex(tdec.index, fill_value=0.0) / (tdec - t0).loc[tdec.index].dt.total_seconds()
print("flow_efficiency p50:", round(float(fe.median()), 6), "| active p50 min:", round(float(act_s.reindex(tdec.index, fill_value=0.0).median() / 60), 1))
```

- **Ожидаемое число:** `flow_efficiency p50: 0.001088 | active p50 min: 25.3`.
- **Как трактовать и типичная ошибка:** суммирование сегментов без объединения нарушает инвариант `active_s <= lead_decision` на `57` параллельных кейсах.

---

## 7. Разделение ожидания: доля `wait_client_call` и очередь `sum(queue_s)`

- **Определение:** доля клиентского ожидания звонка в общем фонде времени до решения и медиана внутренней очереди по экземплярам.

```python
import pandas as pd, numpy as np
df = pd.read_parquet("ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet").sort_values(["case_id", "ts"])
tdec = df[df["activity"].isin(["A_Pending", "A_Cancelled", "A_Denied"])].groupby("case_id")["ts"].min()
cut = df["case_id"].map(tdec).fillna(df["case_id"].map(df.groupby("case_id")["ts"].max()))
d = df.assign(ts_to=df.groupby("case_id")["ts"].shift(-1)).dropna(subset=["ts_to"])
d = d[d["ts"] < cut.loc[d.index]].copy()
d["gap"] = (pd.Series(np.minimum(d["ts_to"].to_numpy(), cut.loc[d.index].to_numpy()), index=d.index) - d["ts"]).dt.total_seconds()
is_client = (~d["resource"].eq("User_1")) & d["activity"].isin(["W_Call after offers", "W_Call incomplete files"]) & d["lifecycle:transition"].isin(["suspend", "ate_abort"])
w = df[df["EventOrigin"].eq("Workflow")].sort_values(["case_id", "activity", "ts"]).copy()
w["inst"] = w["lifecycle:transition"].eq("schedule").groupby([w["case_id"], w["activity"]]).cumsum()
q_s = (w[w["lifecycle:transition"].isin(["start", "resume"])].groupby(["case_id", "activity", "inst"])["ts"].min() - w.groupby(["case_id", "activity", "inst"])["ts"].min()).dt.total_seconds()
print("wait_client_call share:", round(float(d.loc[is_client, "gap"].sum() / d["gap"].sum()), 4),
      "| queue_sum p50 h:", round(float(q_s.groupby("case_id").sum(min_count=1).reindex(df["case_id"].unique(), fill_value=0).median() / 3600), 2))
```

- **Ожидаемое число:** `wait_client_call share: 0.7123 | queue_sum p50 h: 1.61`.
- **Как трактовать и типичная ошибка:** интервальная доля `wait_employee` близка к нулю из-за перекрытия `schedule` маркером; реальную очередь сотрудников (`1.61 ч`) нельзя ни обнулять на словах, ни складывать с интервальными долями.

---

## 8. Таймер повторного контакта (follow-up `+4` календарных дня)

- **Определение:** доля вторых активных касаний `W_Call after offers` после `O_Sent*`, попавших точно в правило «`+4` дня, воскресенье → понедельник» по календарю Амстердама.

```python
import pandas as pd
df = pd.read_parquet("ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet")
sent = df[df["activity"].str.startswith("O_Sent", na=False)].groupby("case_id")["ts"].min()
ev = df[df["activity"].eq("W_Call after offers") & df["lifecycle:transition"].isin(["start", "resume"])].sort_values(["case_id", "ts"]).copy()
ev["n"] = ev.groupby("case_id").cumcount()
f = pd.concat([sent.rename("sent"), ev[ev["n"].eq(1)].set_index("case_id")["ts"].rename("follow")], axis=1).dropna()
f = f[f["follow"] >= f["sent"]]
ds = pd.to_datetime(f["sent"].dt.tz_convert("Europe/Amsterdam").dt.date)
df_ = pd.to_datetime(f["follow"].dt.tz_convert("Europe/Amsterdam").dt.date)
tgt = (ds + pd.Timedelta(days=4)).pipe(lambda s: s.where(s.dt.day_of_week != 6, s + pd.Timedelta(days=1)))
print("followup_n:", len(f), "on_rule:", int((df_ == tgt).sum()), "share:", round(float((df_ == tgt).mean()), 4), "no_followup:", int(sent.size - len(f)))
```

- **Ожидаемое число:** `followup_n: 25142 on_rule: 21430 share: 0.8524 no_followup: 6220`.
- **Как трактовать и типичная ошибка:** сравнивать `tz-aware` полуночи через `==` на переходе летнего/зимнего времени CEST→CET (даёт 310 ложных отклонений) или считать первичный автостарт `n == 0` человеческим контактом.

---

## 9. Сценарий учётного автозакрытия через 21 сутки тишины

- **Определение:** охват отмен с финальной паузой `≥ 21 сут` и сдвиг квантилей `p50` / `p75` `lead_decision`.

```python
import pandas as pd
df = pd.read_parquet("ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet").sort_values(["case_id", "ts"])
t0 = df.groupby("case_id")["ts"].min()
tdec = df[df["activity"].isin(["A_Pending", "A_Cancelled", "A_Denied"])].groupby("case_id")["ts"].min()
c = df.assign(prev=df.groupby("case_id")["ts"].shift()).query("activity == 'A_Cancelled'").copy()
c["ih"] = (c["ts"] - c["prev"]).dt.total_seconds() / 3600
aff = c[c["ih"] >= 21 * 24]
lead = (tdec - t0).dt.total_seconds() / 3600
new_lead = lead - (aff.set_index("case_id")["ih"] - 21 * 24).reindex(lead.index, fill_value=0.0)
print("affected:", len(aff), round(len(aff) / 10431, 4),
      "delta_p50_h:", round(float(lead.median() - new_lead.median()), 1),
      "delta_p75_h:", round(float(lead.quantile(0.75) - new_lead.quantile(0.75)), 2),
      "wip_days:", round(float((aff["ih"] - 21 * 24).sum() / 24)))
```

- **Ожидаемое число:** `affected: 7787 0.7465 delta_p50_h: 0.0 delta_p75_h: 114.85 wip_days: 45065`.
- **Как трактовать и типичная ошибка:** все `7 787` затронутых отмен лежат правее медианы (`457.6 ч`), поэтому `p50` не меняется (`0.0 ч`), а выигрыш сосредоточен в хвосте и WIP.

---

## 10. Конверсия по `Selected` и отличие от `Accepted`

- **Определение:** доля заявок, где хотя бы один оффер подписан клиентом (`Selected == True`), в целом и по числу офферов.

```python
import pandas as pd
df = pd.read_parquet("ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet")
o = df[df["activity"].eq("O_Create Offer")].copy()
sel = o["Selected"].isin([True, "True"]).groupby(o["case_id"]).any()
acc = o["Accepted"].isin([True, "True"]).groupby(o["case_id"]).any()
cnt = o.groupby("case_id").size()
print("Selected case:", round(float(sel.mean()), 4), "| n=1:", round(float(sel[cnt == 1].mean()), 4),
      "| n>=2:", round(float(sel[cnt >= 2].mean()), 4), "| Accepted case:", round(float(acc.mean()), 4))
```

- **Ожидаемое число:** `Selected case: 0.6909 | n=1: 0.6753 | n>=2: 0.7324 | Accepted case: 0.7304`.
- **Как трактовать и типичная ошибка:** проверка `o["Selected"].notna()` даёт ложные `100%`, так как колонка заполнена булевыми объектами `True`/`False` на всех строках `O_Create Offer`.

---

## 11. Строгий переход `W_Call after offers → A_Cancelled` и сопоставимый sojourn

- **Определение:** число отмен с непосредственно предшествующим событием `W_Call after offers` и медиана последнего интервала тишины.

```python
import pandas as pd
df = pd.read_parquet("ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet").sort_values(["case_id", "ts"])
e = df.assign(nxt=df.groupby("case_id")["activity"].shift(-1), nts=df.groupby("case_id")["ts"].shift(-1))
s = e[e["activity"].eq("W_Call after offers") & e["nxt"].eq("A_Cancelled")].copy()
s["h"] = (s["nts"] - s["ts"]).dt.total_seconds() / 3600
g = df[df["activity"].eq("W_Call after offers")].groupby("case_id")["ts"]
soj = (g.max() - g.min()).dt.total_seconds() / 3600
print("strict cases:", s["case_id"].nunique(), "share:", round(s["case_id"].nunique() / 10431, 4),
      "last_gap_p50_h:", round(float(s["h"].median()), 1),
      "sojourn_all_p50_h:", round(float(soj.median()), 1),
      "sojourn_strict_p50_h:", round(float(soj.loc[soj.index.isin(s["case_id"])].median()), 1))
```

- **Ожидаемое число:** `strict cases: 8539 share: 0.8186 last_gap_p50_h: 640.9 sojourn_all_p50_h: 239.1 sojourn_strict_p50_h: 736.6`.
- **Как трактовать и типичная ошибка:** нельзя напрямую сравнивать `640.9 ч` (выборка `8 539` отмен) с `239.1 ч` (все `31 362` кейса); на тех же `8 539` отменах sojourn равен `736.6 ч`.

---

## 12. Передача работы `E1`, ночной режим и выходные (`Europe/Amsterdam`)

- **Определение:** доля смен исполнителя по сегментам против событий, доля `User_1` ночью и доля выходных у людей.

```python
import pandas as pd
df = pd.read_parquet("ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet").sort_values(["case_id", "ts"])
seg = df[df["EventOrigin"].eq("Workflow") & df["lifecycle:transition"].isin(["start", "resume"]) & df["resource"].ne("User_1")].copy()
seg["pr"] = seg.groupby("case_id")["resource"].shift()
hum = df[df["resource"].ne("User_1")].copy()
hum["pr"] = hum.groupby("case_id")["resource"].shift()
ams = df["ts"].dt.tz_convert("Europe/Amsterdam")
night = ams.dt.hour.isin([0, 1, 2, 3, 4, 5, 22, 23])
print("E1:", round(float((seg.dropna(subset=["pr"]).eval("resource != pr")).mean()), 4),
      "naive:", round(float((hum.dropna(subset=["pr"]).eval("resource != pr")).mean()), 4),
      "night_User1:", round(float(df.loc[night, "resource"].eq("User_1").mean()), 4),
      "human_night:", round(float(night[df["resource"].ne("User_1")].mean()), 5),
      "human_weekend:", round(float(ams[df["resource"].ne("User_1")].dt.day_of_week.isin([5, 6]).mean()), 4))
```

- **Ожидаемое число:** `E1: 0.7257 naive: 0.1818 night_User1: 0.9759 human_night: 0.00042 human_weekend: 0.0628`.
- **Как трактовать и типичная ошибка:** объединять вечернюю смену (`18:00–22:00`, когда работают операторы) с глубокой ночью (`22:00–06:00`, когда работает конвейер `User_1`).

---

## 13. Экземпляры `W_Complete application` (граница по `schedule`) и варианты маршрутов

- **Определение:** проверка числа экземпляров `W_Complete application` и покрытия топ-20 вариантов.

```python
import pandas as pd
df = pd.read_parquet("ProcessAnalysis/HW3_ProcessMining/artifacts/events.parquet").sort_values(["case_id", "ts"])
wc_sched = df[df["activity"].eq("W_Complete application") & df["lifecycle:transition"].eq("schedule")]
vc = df.groupby("case_id")["activity"].agg(tuple).value_counts()
print("W_Complete instances:", len(wc_sched), "median_per_case:", float(wc_sched.groupby("case_id").size().median()),
      "| variants:", len(vc), "top1:", round(float(vc.iloc[0] / 31509), 4), "top20:", round(float(vc.head(20).sum() / 31509), 4))
```

- **Ожидаемое число:** `W_Complete instances: 31532 median_per_case: 1.0 | variants: 15930 top1: 0.0335 top20: 0.1959`.
- **Как трактовать и типичная ошибка:** нарезка экземпляров по смене `activity` рвёт одну задачу вклинившимися маркерами (`84 205` кусков и ложная медиана `3` вместо `1`).

---

## 14. Пять эталонных заявок для ручного разбора (закреплены в таймлайне на Стр. 3)

| Профиль кейса | `case_id` | Характеристика в журнале |
|---|---|---|
| Быстрый отказ | `Application_968189026` | `10` событий, `0.056 ч` (`3.4 мин`), мгновенный `A_Denied` |
| Глубокая переделка | `Application_561182430` | `147` событий, `9` экземпляров `W_Validate application`, исход `A_Pending` |
| Выброшенная работа (`ate_abort`) | `Application_1000086665` | `W_Complete application` оборван через `ate_abort`, затем `A_Cancelled` (`782.8 ч`) |
| Максимум мультиоффера | `Application_287203067` | `10` офферов `O_Create Offer` (максимум по логу), `134` события |
| Цензурированный (без решения) | `Application_1259391556` | `61` событие, `2 348.1 ч` (`97.8 сут`) без единого терминального события |
