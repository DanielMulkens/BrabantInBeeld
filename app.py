from html import escape
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from agent import ask
from config import DEFAULT_START, MODEL, PROVINCE, SOURCE
from data import DataError, Population, load_population
from tools import compare_population, get_population, number, percent

st.set_page_config(page_title="Brabant in Beeld", page_icon="📊", layout="wide")
INK = "#20221D"
TEAL = "#356961"
MINT = "#ABDCCE"


def plot(fig, height: int, right_margin: int = 10) -> None:
    fig.update_layout(height=height, separators=",.", margin=dict(t=10, l=0, b=0, r=right_margin),
                      showlegend=False, font=dict(color=INK, family="Arial", size=13),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      hoverlabel=dict(bgcolor=INK, font_color="white"))
    fig.update_xaxes(gridcolor="#E0E5DA", zerolinecolor="#ADB6A4")
    fig.update_yaxes(gridcolor="#E0E5DA")
    st.plotly_chart(fig, width="stretch", theme=None, config={"displaylogo": False, "locale": "nl"})


def trend(data: Population, region: str, start: int, end: int) -> None:
    result = get_population(data, region, start, end)
    st.subheader(f"Inwoners van {region}")
    a, b, c = st.columns(3)
    a.metric(f"1 januari {end}", number(result["population"]) if result["population"] is not None else "Onbekend")
    change = result.get("change")
    difference = number(change) if change is not None else "—"
    b.metric(f"Verschil sinds {start}", "+" + difference if change and change > 0 else difference)
    c.metric("Verandering in %", percent(result["percent"]) if result.get("percent") is not None else "—")
    series = data.counts.loc[start:end, region]
    if "error" in result:
        st.info(result["error"] + " De grafiek toont alleen de laatste aaneengesloten reeks na herindeling.")
        series = series.loc[max([start] + [y for y in data.changes.get(region, set()) if y <= end]):]
    if series.notna().any():
        fig = px.line(x=series.index, y=series, markers=True, labels={"x": "1 januari", "y": "Inwoners"})
        fig.update_traces(line_color=INK, line_width=4, marker_size=12,
                          marker_color=MINT, marker_line_color=INK, marker_line_width=2,
                          hovertemplate="1 januari %{x}<br>%{y:,.0f} inwoners<extra></extra>")
        fig.update_xaxes(dtick=1, tickformat="d", showgrid=False, title=None)
        fig.update_yaxes(tickformat=",.0f", title=None)
        plot(fig, 310)


def growth(data: Population, start: int, end: int) -> None:
    st.subheader(f"Groei per gemeente · {start}–{end}")
    comparison = compare_population(data, ["all"], start, end)
    frame = pd.DataFrame(comparison["rows"])
    if comparison["excluded"]:
        with st.expander(f"{len(comparison['excluded'])} gemeenten buiten de vergelijking"):
            for row in comparison["excluded"]:
                st.write(row["region"] + " · " + row["error"])
    if frame.empty or frame.percent.dropna().empty:
        st.info("Geen vergelijkbare groeipercentages voor deze periode.")
        return
    frame = frame.dropna(subset=["percent"])
    high, low = frame.iloc[0], frame.iloc[-1]
    st.write(f"**{high.region}** heeft de hoogste groei ({percent(high.percent)}), "
             f"**{low.region}** de laagste ({percent(low.percent)}).")
    mode = st.radio("Toon gemeenten", ["Hoogste en laagste", "Alle gemeenten"], horizontal=True)
    if mode == "Hoogste en laagste" and len(frame) > 10:
        frame = pd.concat([frame.head(5), frame.tail(5)])
    fig = px.bar(frame, x="percent", y="region", orientation="h", color="decline",
                 color_discrete_map={False: INK, True: "#B03D24"}, custom_data=["change"],
                 labels={"percent": "Verandering (%)", "region": ""})
    fig.update_yaxes(categoryorder="array", categoryarray=frame.region.tolist(), autorange="reversed",
                     automargin=True, tickfont_size=12)
    fig.update_xaxes(automargin=True, ticksuffix="%")
    fig.update_traces(hovertemplate="%{y}<br>%{x:+.2f}% · %{customdata[0]:+,.0f} inwoners<extra></extra>")
    # Keep labels to the right of each bar, away from the municipality names.
    for row in frame.itertuples():
        fig.add_annotation(x=max(0, row.percent), y=row.region, text=percent(row.percent),
                           showarrow=False, xanchor="left", xshift=5, font=dict(color=INK, size=13))
    plot(fig, 65 + 33 * len(frame), right_margin=66)


def distribution(data: Population, year: int) -> None:
    st.subheader(f"Verdeling over gemeenten op 1 januari {year}")
    counts = data.counts.loc[year, data.municipalities].dropna().sort_values(ascending=False)
    if counts.empty:
        st.info("Geen gemeentecijfers beschikbaar.")
        return
    if len(counts) != len(data.municipalities):
        st.info(f"Voor {len(data.municipalities) - len(counts)} huidige gemeenten ontbreekt een cijfer. "
                "Voormalige gemeenten vallen buiten deze verdeling.")
    st.write("De grootste gemeenten zijn " + ", ".join(
        f"**{name}** ({number(value)})" for name, value in counts.head(3).items()) + ".")
    fig = px.treemap(names=counts.index, parents=[""] * len(counts), values=counts,
                     color=counts, color_continuous_scale=[MINT, "#74AC9F", TEAL, INK])
    fig.update_layout(coloraxis_showscale=False)
    fig.update_traces(texttemplate="%{label}<br>%{value:,.0f}",
                      hovertemplate="%{label}<br>%{value:,.0f} inwoners<extra></extra>")
    plot(fig, 460)


def dashboard(data: Population) -> None:
    years = list(data.counts.index)
    a, b, c = st.columns([1, 1, 2])
    start = a.selectbox("Beginjaar", years[:-1], index=years.index(DEFAULT_START))
    end = b.selectbox("Eindjaar", [y for y in reversed(years) if y > start])
    region = c.selectbox("Regio in de tijdlijn", [PROVINCE] + data.municipalities)
    if region != PROVINCE or end != data.latest:
        st.caption(f"{PROVINCE} · 1 januari {data.latest} · {number(data.counts.at[data.latest, PROVINCE])} inwoners")
    trend(data, region, start, end)
    st.divider()
    growth(data, start, end)
    st.divider()
    distribution(data, end)
    st.caption("Gemeente-indeling van 2026. Cijfers volgen de grenzen op de peildatum. "
               "Kleine grenscorrecties kunnen de groei beïnvloeden.")


@st.cache_data(ttl=86400, show_spinner="Inwonertallen ophalen bij CBS…")
def cached_population() -> Population:
    return load_population()


st.html(Path(__file__).with_name("style.css"))
st.html(f"""
<header class="masthead">
  <div>
    <a href="{SOURCE}" target="_blank" rel="noopener noreferrer">CBS StatLine ↗</a>
    <h1>Brabant in <span>Beeld.</span></h1>
    <p>Inwoners van Noord-Brabant op 1 januari</p>
  </div>
</header>
""")
try:
    population = cached_population()
except DataError as error:
    st.error(str(error))
    if st.button("Opnieuw laden"):
        st.rerun()
    st.stop()

def message(role: str, content: str, trace: list | None = None) -> None:
    if role == "user":
        st.html(f'<div class="my-question">{escape(content)}</div>')
        return
    with st.chat_message(role, avatar=":material/query_stats:"):
        st.markdown(content)
        if trace:
            st.caption(f"[CBS · 70072ned]({SOURCE}) · Peildatum 1 januari")
            with st.expander("Bekijk toolaanroepen en CBS-resultaten"):
                st.json(trace, expanded=2)


def conversation(data: Population) -> None:
    records = st.session_state.setdefault("chat", [])
    with st.container(key="talk", border=True):
        with st.container(horizontal=True, vertical_alignment="center", key="chat_header"):
            st.html(f'<div class="chat-title">AI-assistent <small>Lokaal · {escape(MODEL)}</small></div>')
            if st.button("Nieuw gesprek", icon=":material/add:", key="reset_chat"):
                records.clear()
        history = st.container(height=430, border=False, autoscroll=True, key="history")
        with history:
            for record in records:
                message(**record)
            if not records:
                welcome = st.empty()
                welcome.html("""
                <div class="welcome">
                  <div class="chat-symbol" aria-hidden="true">•••</div>
                  <h2>Wat wil je weten?</h2>
                  <p>Vraag naar inwonertallen of vergelijk Brabantse gemeenten.</p>
                </div>
                """)
        with st.container(key="composer"):
            question = st.chat_input("Stel je vraag…", max_chars=500)
        if question:
            if not records:
                welcome.empty()
            with history:
                message("user", question)
                context = [{"role": r["role"], "content": r["content"]} for r in records[-6:]]
                with st.spinner("De assistent raadpleegt de CBS-cijfers…"):
                    answer, trace = ask(data, question, context)
                records.extend([dict(role="user", content=question),
                                dict(role="assistant", content=answer, trace=trace)])
                message("assistant", answer, trace)


view = st.segmented_control("Weergave", ["Dashboard", "AI-assistent"], default="Dashboard",
                            label_visibility="collapsed")
if view == "AI-assistent":
    conversation(population)
else:
    dashboard(population)
    st.caption(f"[CBS StatLine · Regionale kerncijfers Nederland, 70072ned]({SOURCE})")
