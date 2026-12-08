"""HW3 Process Mining Diagnostic Tool — Entrypoint (Home).

Reads only artifacts/gold/*. Launches from repository root:
    streamlit run ProcessAnalysis/HW3_ProcessMining/Главная.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

BASE = Path(__file__).resolve().parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import ui  # noqa: E402

ui.setup_page(
    "Кредитная заявка живёт ~19 суток при ~25 минутах работы: где теряется время?",
    "Диагностический инструмент владельца процесса кредитной заявки (BPI Challenge 2017 · исторический закрытый журнал, без имитации онлайн-мониторинга)",
)

m = ui.load_json("metrics.json")
d = ui.load_json("decision.json")

ui.why_and_def(
    "Руководителю операционного блока нужно принять конкретное управленческое решение: "
    "менять ли политику контакта с клиентом после отправки оффера (таймер повторного звонка, "
    "авто-напоминания, правило раннего закрытия неактивных заявок).",
    "Все показатели рассчитаны детерминированным пайплайном bronze → silver → gold поверх "
    f"{ui.fmt_int(m['n_events'])} событий ({ui.fmt_int(m['n_cases'])} заявок) и считываются приложением "
    "исключительно из предрассчитанного слоя gold (metrics.json, kpi.json, decision.json, *.parquet).",
)

# ---- Top executive summary strip ----
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric(
    "Время до решения (p50)",
    f"{m['lead_decision_p50_h'] / 24:.2f} сут",
    f"p95: {m['lead_decision_p95_h'] / 24:.1f} сут ({ui.fmt_num(m['lead_decision_p50_h'], 1)} ч)",
    delta_color="off",
)
c2.metric(
    "Активная работа (p50)",
    f"{m['active_union_p50_min']:.1f} мин",
    f"flow efficiency: {m['flow_efficiency_p50'] * 100:.3f}%",
    delta_color="off",
)
c3.metric(
    "Ожидание клиента (звонки)",
    f"≥ {m['wait_wait_client_call_share'] * 100:.1f}%",
    f"очередь по экз. p50: {m['queue_sum_median_h']:.2f} ч",
    delta_color="off",
)
c4.metric(
    "Конверсия заявки (Selected)",
    f"{m['selected_conversion'] * 100:.2f}%",
    f"2+ оффера: {m['selected_conversion_multi'] * 100:.2f}%",
    delta_color="off",
)
c5.metric(
    "Отмены после обзвона",
    f"{m['cancel_after_call_share'] * 100:.1f}% отмен",
    f"тишина до отмены p50: {m['cancel_after_call_median_h'] / 24:.1f} сут",
    delta_color="off",
)

st.divider()

left, right = st.columns([1.35, 1.0], gap="large")
with left:
    st.subheader("Ключевая управленческая развилка")
    st.markdown(
        f"**Адресат:** {d['addressee']}  \n"
        f"**Владелец решения:** {d['owner']}\n\n"
        f"**Главная находка:** {d['finding']}\n\n"
        f"**Предлагаемое изменение:** {d['proposed_change']}"
    )
    st.info(
        "Пороги на KPI-карточках имеют статус `assumed` (`not_agreed_with_process_owner`): "
        "в журнале нет внутренних нормативов банка, поэтому цветовая индикация задаёт "
        "рабочую шкалу обсуждения с владельцем процесса, а не внешний SLA."
    )

with right:
    st.subheader("Контраст масштаба: 19 суток жизни заявки")
    comp_df = pd.DataFrame(
        [
            {
                "Составляющая": "Ожидание клиента (звонки, ≥ нижн. гр.)",
                "Часов в фонде": m["wait_wait_client_call_share"]
                * m["lead_decision_p50_h"],
                "Доля": f"{m['wait_wait_client_call_share'] * 100:.2f}%",
                "Цвет": ui.PALETTE["blue"],
            },
            {
                "Составляющая": "Паузы прочих задач (документы / валидация)",
                "Часов в фонде": m["wait_pause_other_share"] * m["lead_decision_p50_h"],
                "Доля": f"{m['wait_pause_other_share'] * 100:.2f}%",
                "Цвет": ui.PALETTE["sky"],
            },
            {
                "Составляющая": "Системный такт и маркеры состояний",
                "Часов в фонде": (
                    m["wait_system_cycle_share"] + m["wait_marker_gap_share"]
                )
                * m["lead_decision_p50_h"],
                "Доля": f"{(m['wait_system_cycle_share'] + m['wait_marker_gap_share']) * 100:.2f}%",
                "Цвет": ui.PALETTE["slate"],
            },
            {
                "Составляющая": "Активная работа сотрудников",
                "Часов в фонде": m["wait_active_work_share"] * m["lead_decision_p50_h"],
                "Доля": f"{m['wait_active_work_share'] * 100:.3f}%",
                "Цвет": ui.PALETTE["green"],
            },
        ]
    )
    fig = go.Figure(
        go.Bar(
            y=comp_df["Составляющая"],
            x=comp_df["Часов в фонде"],
            orientation="h",
            text=comp_df["Доля"],
            textposition="outside",
            marker_color=comp_df["Цвет"],
            hovertemplate=(
                f"<b>%{{y}}</b><br>Эквивалент на медиану {m['lead_decision_p50_h']:.1f} ч: "
                "%{{x:.2f}} ч (%{{text}})<extra></extra>"
            ),
        )
    )
    fig = ui.style_fig(
        fig, height=290, margin={"l": 10, "r": 55, "t": 18, "b": 28}, legend_top=False
    )
    fig.update_xaxes(
        title=f"Часов (в пересчёте на медианную заявку {m['lead_decision_p50_h']:.1f} ч)",
        range=[0, m["lead_decision_p50_h"] * 0.9],
    )
    fig.update_yaxes(autorange="reversed")
    st.plotly_chart(fig, width="stretch")

st.subheader("Маршрут принятия решения (7 разделов инструмента)")
nav_rows = pd.DataFrame(
    [
        {
            "Страница": "1. Протокол решения",
            "Вопрос руководителя": "Что менять в политике контакта, какой выигрыш ожидать и как проверить?",
            "Ключевой факт из данных": f"Таймер +4 дн. ({m['followup_on_rule_share'] * 100:.1f}% в правиле); закрытие ≥21 дн. снимает {ui.fmt_int(m['early_close_total_saving_d'])} кейсо-сут WIP",
        },
        {
            "Страница": "2. Куда уходит время",
            "Вопрос руководителя": "Где теряются 19 суток: у сотрудников банка, у клиента или в календаре?",
            "Ключевой факт из данных": f"Клиент ≥{m['wait_wait_client_call_share'] * 100:.1f}%, нерабочее окно {m['nonwork_share'] * 100:.2f}%, очередь экз. p50 {m['queue_sum_median_h']:.2f} ч",
        },
        {
            "Страница": "3. Цикл обзвона и отмены",
            "Вопрос руководителя": "Как устроен дозвон после оффера и сколько заявок умирает в тишине?",
            "Ключевой факт из данных": f"{m['cancel_after_call_share'] * 100:.2f}% отмен идут сразу после W_Call after offers (медиана тишины {m['cancel_after_call_median_h']:.1f} ч)",
        },
        {
            "Страница": "4. Маршруты и повторы",
            "Вопрос руководителя": "Предсказуем ли маршрут заявки, сколько работы переделывается и выбрасывается?",
            "Ключевой факт из данных": f"{ui.fmt_int(m['n_variants'])} вариантов (топ-20 = {m['variants_top20_share'] * 100:.1f}%); ate_abort = {m['end_reason_ate_abort_share'] * 100:.1f}% экз.",
        },
        {
            "Страница": "5. Люди и передача работы",
            "Вопрос руководителя": "Дробится ли заявка между сотрудниками и кто работает ночью / в выходные?",
            "Ключевой факт из данных": f"E1 = {m['e1_segments']:.4f} (против наивных {m['e1_naive']:.4f}); ночь у User_1 = {m['night_system_share'] * 100:.2f}%",
        },
        {
            "Страница": "6. Паспорт и качество данных",
            "Вопрос руководителя": "Насколько чист лог, как учтена цензура и где ловушки интерпретации?",
            "Ключевой факт из данных": f"Цензура {m['censored']} кейсов (p50 {m['censored_p50_h']:.1f} ч = {m['censored_p50_h'] / 24:.1f} сут); A_Accepted ≠ решение",
        },
        {
            "Страница": "7. Карта потерь TIMWOOD",
            "Вопрос руководителя": "Какие виды операционных потерь измеримы по журналу, а для каких данных нет?",
            "Ключевой факт из данных": "7 из 8 категорий оцифрованы из gold; Transport — честное «нет данных в логе»",
        },
    ]
)
st.dataframe(nav_rows, width="stretch", hide_index=True)

c_nav1, c_nav2, c_nav3, c_nav4 = st.columns(4)
c_nav1.page_link(
    "pages/1_Протокол_решения.py", label="1. Протокол решения и 5 KPI", icon="📋"
)
c_nav2.page_link("pages/2_Куда_уходит_время.py", label="2. Куда уходит время", icon="⏱️")
c_nav3.page_link(
    "pages/3_Цикл_обзвона_и_отмены.py", label="3. Цикл обзвона и отмены", icon="📞"
)
c_nav4.page_link(
    "pages/4_Маршруты_и_повторы.py", label="4. Маршруты и повторы", icon="🔀"
)

c_nav5, c_nav6, c_nav7, _ = st.columns(4)
c_nav5.page_link(
    "pages/5_Люди_и_передача_работы.py", label="5. Люди и передача работы", icon="👥"
)
c_nav6.page_link(
    "pages/6_Паспорт_и_качество_данных.py",
    label="6. Паспорт и качество данных",
    icon="🛡️",
)
c_nav7.page_link(
    "pages/7_Карта_потерь_TIMWOOD.py", label="7. Карта потерь TIMWOOD", icon="🗺️"
)

ui.caveat(
    "Журнал наблюдательный (заявки 2016 года), рандомизированного эксперимента нет — все связи "
    "являются статистическими ассоциациями, а не причинным эффектом. Данные о стоимости минуты "
    "труда и ставках фондирования в журнале отсутствуют, поэтому денежные оценки не выдумываются."
)
