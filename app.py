"""
AI Stock Research Agent — Streamlit app (version 1)
=====================================================
Run it with:
    python3 -m streamlit run app.py

Type a ticker (e.g. NVDA), press "Run Research", and the app fetches
live data with yfinance, scores the stock on 7 transparent criteria,
and shows the report with charts. Nothing is invented — missing data
shows as "Not available" and scores neutral.

This is a research / decision-support tool, NOT financial advice.
"""

import io
import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from research_agent import (
    BANDS,
    DISCLAIMER,
    build_report,
    pct,
    money,
    save_excel,
    save_json,
)

st.set_page_config(page_title="AI Stock Research Agent",
                  page_icon="📈", layout="wide")

st.title("📈 AI Stock Research Agent")
st.warning("⚠️ " + DISCLAIMER)

# ---------------------------------------------------------------------------
# Top 5 screener — AI stocks scoring 85+
# ---------------------------------------------------------------------------
WATCHLIST = ["NVDA", "MSFT", "GOOGL", "AMZN", "AMD",
             "AVGO", "PLTR", "META", "ORCL", "TSLA"]
MIN_SCORE = 85

st.subheader("🏆 Top 5 AI Stocks (Score 85+)")
if st.button("Run Top 5 Screener"):
    results = []
    progress = st.progress(0)
    for i, sym in enumerate(WATCHLIST, start=1):
        with st.spinner(f"Researching {sym} ({i}/{len(WATCHLIST)})..."):
            try:
                r = build_report(sym)
                results.append({
                    "Ticker": r["ticker"],
                    "Company": r["company"]["name"],
                    "AI Score": r["ai_score"],
                    "Recommendation": r["recommendation"],
                    "Risk": r["risk_level"],
                    "Price": r["company"]["current_price"],
                })
            except Exception as exc:
                st.warning(f"{sym} failed: {exc}")
        progress.progress(i / len(WATCHLIST))
    top5 = sorted([x for x in results if x["AI Score"] >= MIN_SCORE],
                  key=lambda x: x["AI Score"], reverse=True)[:5]
    st.session_state["top5"] = top5
    st.session_state["screened_all"] = results

if "top5" in st.session_state:
    if st.session_state["top5"]:
        st.dataframe(pd.DataFrame(st.session_state["top5"]),
                     use_container_width=True)
    else:
        st.info("No stock scored 85 or above in this run. "
                "Scores for all 10 are below.")
    with st.expander("See all 10 scores"):
        st.dataframe(pd.DataFrame(sorted(
            st.session_state["screened_all"],
            key=lambda x: x["AI Score"], reverse=True)),
            use_container_width=True)
        
# ---------------------------------------------------------------------------
# Input
# ---------------------------------------------------------------------------
ticker = st.text_input("Stock symbol", value="NVDA").upper().strip()
run = st.button("🔍 Run Research", type="primary")

if run and ticker:
    with st.spinner(f"Researching {ticker} — fetching live data..."):
        try:
            report = build_report(ticker)
        except Exception as exc:
            st.error(f"Research failed: {exc}")
            st.stop()

    st.session_state["report"] = report

report = st.session_state.get("report")
if not report:
    st.info("Enter a ticker above and press **Run Research** to start.")
    st.stop()

company = report["company"]

# ---------------------------------------------------------------------------
# Header: company + score
# ---------------------------------------------------------------------------
st.header(f"{report['ticker']} — {company['name']}")
st.write(f"**Sector:** {company['sector']} | **Industry:** "
         f"{company['industry']} | **Price:** "
         f"${company['current_price']} ({company['price_date']}) | "
         f"**Market cap:** {money(company['market_cap'])}")

col1, col2, col3, col4 = st.columns(4)
col1.metric("AI Research Score", f"{report['ai_score']} / 100")
col2.metric("Recommendation", report["recommendation"])
col3.metric("Risk level", report["risk_level"])
col4.metric("Growth outlook", report["growth_outlook"])
st.caption(f"Investment horizon: {report['investment_horizon']} | "
           f"Generated: {report['generated_at_utc']}")

# ---------------------------------------------------------------------------
# Score breakdown (table + bar chart)
# ---------------------------------------------------------------------------
st.subheader("Score breakdown")
rows = []
for key, b in report["score_breakdown"].items():
    rows.append({
        "Criterion": b["label"],
        "Weight": f"{int(b['weight'] * 100)}%",
        "Score": b["score"],
        "Weighted points": b["weighted_points"],
        "Note": b["note"] or "—",
    })
breakdown_df = pd.DataFrame(rows)
st.dataframe(breakdown_df, use_container_width=True)

fig = go.Figure(go.Bar(
    x=[b["score"] for b in report["score_breakdown"].values()],
    y=[b["label"] for b in report["score_breakdown"].values()],
    orientation="h",
    marker_color="#2E9BFF",
    text=[f"{b['score']}" for b in report["score_breakdown"].values()],
    textposition="outside",
))
fig.update_layout(title="Criterion scores (0–100)",
                  xaxis_range=[0, 105], height=380)
st.plotly_chart(fig, use_container_width=True)

st.caption("Recommendation bands: 85–100 Strong Buy · 70–84 Buy · "
           "50–69 Hold · 30–49 Sell · 0–29 Strong Sell. "
           "These weights and thresholds are starting assumptions — "
           "they have not been backtested.")

# ---------------------------------------------------------------------------
# Price chart with SMA / EMA overlays
# ---------------------------------------------------------------------------
st.subheader("Price chart (1 year) with SMA 50 and EMA 20")
series = pd.DataFrame(report["price_series"])
if not series.empty:
    fig2 = go.Figure()
    fig2.add_trace(go.Scatter(x=series["date"], y=series["close"],
                              name="Close", line=dict(color="#2E9BFF")))
    fig2.add_trace(go.Scatter(x=series["date"], y=series["sma_50"],
                              name="SMA 50", line=dict(color="orange")))
    fig2.add_trace(go.Scatter(x=series["date"], y=series["ema_20"],
                              name="EMA 20", line=dict(color="green")))
    fig2.update_layout(height=420, xaxis_title="Date",
                       yaxis_title="Price ($)")
    st.plotly_chart(fig2, use_container_width=True)

# ---------------------------------------------------------------------------
# Performance, fundamentals, technicals
# ---------------------------------------------------------------------------
st.subheader("Historical performance")
perf = report["performance"]
st.dataframe(pd.DataFrame([
    {"Period": "1 month", "Return": pct(perf["return_1m"])},
    {"Period": "6 months", "Return": pct(perf["return_6m"])},
    {"Period": "1 year", "Return": pct(perf["return_1y"])},
    {"Period": "5 years", "Return": pct(perf["return_5y"])},
    {"Period": "5 years (annualised)",
     "Return": pct(perf["return_5y_annualised"])},
    {"Period": "Annualised volatility",
     "Return": pct(perf["volatility_annualised"])},
]), use_container_width=True)

st.subheader("Fundamentals")
f = report["fundamentals"]
st.dataframe(pd.DataFrame([
    {"Metric": "Revenue (TTM)", "Value": money(f["revenue_ttm"])},
    {"Metric": "Revenue growth (YoY)", "Value": pct(f["revenue_growth"])},
    {"Metric": "Earnings growth (YoY)", "Value": pct(f["earnings_growth"])},
    {"Metric": "Profit margin", "Value": pct(f["profit_margin"])},
    {"Metric": "Operating margin", "Value": pct(f["operating_margin"])},
    {"Metric": "Gross margin", "Value": pct(f["gross_margin"])},
    {"Metric": "Return on equity", "Value": pct(f["return_on_equity"])},
    {"Metric": "P/E ratio (trailing)", "Value": f["pe_ratio"] or "Not available"},
    {"Metric": "P/E ratio (forward)", "Value": f["forward_pe"] or "Not available"},
    {"Metric": "Dividend yield", "Value": pct(f["dividend_yield"])},
    {"Metric": "Total debt (latest)", "Value": money(f["total_debt_latest"])},
    {"Metric": "Total assets (latest)", "Value": money(f["total_assets_latest"])},
    {"Metric": "Free cash flow (latest)",
     "Value": money(f["free_cash_flow_latest"])},
]), use_container_width=True)

st.subheader("Technical indicators")
t = report["technicals"]
st.dataframe(pd.DataFrame([
    {"Indicator": "RSI (14)", "Value": t["rsi_14"] or "Not available"},
    {"Indicator": "MACD", "Value": t["macd"] or "Not available"},
    {"Indicator": "MACD signal", "Value": t["macd_signal"] or "Not available"},
    {"Indicator": "MACD histogram",
     "Value": t["macd_histogram"] or "Not available"},
    {"Indicator": "SMA 50", "Value": t["sma_50"] or "Not available"},
    {"Indicator": "SMA 200", "Value": t["sma_200"] or "Not available"},
    {"Indicator": "EMA 20", "Value": t["ema_20"] or "Not available"},
    {"Indicator": "EMA 50", "Value": t["ema_50"] or "Not available"},
    {"Indicator": "Price above SMA 50",
     "Value": "Yes" if t["price_above_sma_50"] else "No"},
    {"Indicator": "Price above SMA 200",
     "Value": "Yes" if t["price_above_sma_200"] else "No"},
]), use_container_width=True)

# ---------------------------------------------------------------------------
# News, competitors, opportunities / risks
# ---------------------------------------------------------------------------
st.subheader("Latest company news")
if report["news"]:
    for n in report["news"]:
        st.write(f"- **{n['date']}** ({n['publisher']}, {n['source']}): "
                 f"{n['title']}")
        if n["url"]:
            st.caption(n["url"])
else:
    st.write("No news found in this run.")

st.subheader("Competitors")
if report["competitors"]:
    st.dataframe(pd.DataFrame([
        {"Symbol": p["symbol"], "Company": p["name"],
         "1-year return": pct(p["return_1y"]),
         "Gross margin": pct(p["gross_margin"]),
         "Market cap": money(p["market_cap"])}
        for p in report["competitors"]
    ]), use_container_width=True)
else:
    st.write("Not available for this ticker in v1.")

st.subheader("Business opportunities")
for o in report["opportunities"]:
    st.write(f"✅ {o}")

st.subheader("Business risks")
for r in report["risks"]:
    st.write(f"⚠️ {r}")

# ---------------------------------------------------------------------------
# Downloads
# ---------------------------------------------------------------------------
st.subheader("Download the report")
json_bytes = json.dumps(report, indent=2, default=str).encode("utf-8")
st.download_button("⬇️ Download JSON report", json_bytes,
                   file_name=f"{report['ticker']}-research.json",
                   mime="application/json")
xlsx_buffer = io.BytesIO()
import tempfile
with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
    save_excel(report, tmp.name)
    tmp_path = tmp.name
with open(tmp_path, "rb") as fh:
    xlsx_bytes = fh.read()
st.download_button("⬇️ Download Excel report", xlsx_bytes,
                   file_name=f"{report['ticker']}-research.xlsx",
                   mime="application/vnd.openxmlformats-officedocument."
                        "spreadsheetml.sheet")

st.divider()
st.caption("⚠️ " + DISCLAIMER)
