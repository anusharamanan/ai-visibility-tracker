"""Streamlit dashboard for the AI visibility tracker.

Run with: streamlit run dashboard/app.py

All query logic lives in aivisibility.storage.repository -- this file only
shapes query results into DataFrames and charts.
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from aivisibility.storage import db, repository as repo

# --- palette (validated categorical/status/diverging slots -- see the
# dataviz skill's reference palette; fixed hue order, never cycled) ---------

PALETTE = {
    "blue": "#2a78d6",
    "orange": "#eb6834",
    "aqua": "#1baf7a",
    "yellow": "#eda100",
    "magenta": "#e87ba4",
    "green": "#008300",
    "violet": "#4a3aa7",
    "red": "#e34948",
}
MUTED_INK = "#898781"
GRIDLINE = "#e1e0d9"
CHART_SURFACE = "#fcfcfb"
PRIMARY_INK = "#0b0b0b"

BRAND_TYPE_COLORS = {"owned": PALETTE["blue"], "competitor": PALETTE["aqua"]}
PLATFORM_COLORS = {
    "anthropic": PALETTE["blue"],
    "openai": PALETTE["orange"],
    "gemini": PALETTE["aqua"],
    "perplexity": PALETTE["yellow"],
}
# Sentiment is polarity, not identity or state -- diverging color job:
# blue/red poles, gray neutral midpoint (see color-formula.md).
SENTIMENT_COLORS = {
    "positive": PALETTE["blue"],
    "negative": PALETTE["red"],
    "neutral": MUTED_INK,
    "unknown": GRIDLINE,
}
# Fixed hue order for the 5 owned brands (adjacent pairlist -- valid for
# bars/lines with up to 8 series). Order matches config/brands.yaml.
OWNED_BRAND_COLORS = {
    "Country Road": PALETTE["blue"],
    "Witchery": PALETTE["orange"],
    "Trenery": PALETTE["aqua"],
    "Mimco": PALETTE["yellow"],
    "Politix": PALETTE["magenta"],
}

ALL_PROVIDERS = ["anthropic", "openai", "gemini", "perplexity"]


def style_fig(fig, legend_title: str | None = None):
    fig.update_layout(
        plot_bgcolor=CHART_SURFACE,
        paper_bgcolor=CHART_SURFACE,
        font_color=PRIMARY_INK,
        legend_title_text=legend_title,
    )
    fig.update_xaxes(gridcolor=GRIDLINE, zerolinecolor=GRIDLINE)
    fig.update_yaxes(gridcolor=GRIDLINE, zerolinecolor=GRIDLINE)
    return fig


def rows_to_df(rows) -> pd.DataFrame:
    return pd.DataFrame([dict(r) for r in rows])


def get_connection():
    # Not cached: sqlite3 connections aren't safe to share across the
    # threads Streamlit uses for different sessions/reruns, and opening a
    # fresh connection to a local sqlite file on every rerun is cheap.
    conn = db.get_connection()
    db.init_schema(conn)
    return conn


def weighted_rate(df: pd.DataFrame, group_cols: list[str]) -> pd.DataFrame:
    """Aggregate total_responses/mentioned_count rows into a correctly
    weighted mention_rate per group (never average the pre-computed rates)."""
    grouped = df.groupby(group_cols, as_index=False)[["total_responses", "mentioned_count"]].sum()
    grouped["mention_rate"] = (grouped["mentioned_count"] / grouped["total_responses"]).round(4)
    return grouped


def main() -> None:
    st.set_page_config(page_title="CRG AI Visibility Tracker", layout="wide")
    st.title("AI Visibility Tracker")
    st.caption("Country Road Group -- brand visibility across AI shopping assistants")

    conn = get_connection()
    runs = repo.list_runs(conn)

    if not runs:
        st.info(
            "No runs yet. From the project root, run:\n\n"
            "`python -m aivisibility.cli run`\n\n"
            "then reload this page."
        )
        return

    runs_df = rows_to_df(runs)
    runs_df["run_option"] = runs_df.apply(
        lambda r: f"#{r['id']} -- {r['started_at']}" + (f" ({r['label']})" if r["label"] else ""), axis=1
    )

    st.sidebar.header("Filters")
    selected_run_option = st.sidebar.selectbox("Run", runs_df["run_option"], index=0)
    selected_run_id = int(runs_df.loc[runs_df["run_option"] == selected_run_option, "id"].iloc[0])

    platform_filter = st.sidebar.multiselect("Platform", ALL_PROVIDERS, default=ALL_PROVIDERS)
    brand_type_filter = st.sidebar.multiselect(
        "Brand type", ["owned", "competitor"], default=["owned", "competitor"]
    )

    def apply_filters(df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return df
        if "platform" in df.columns:
            df = df[df["platform"].isin(platform_filter)]
        if "brand_type" in df.columns:
            df = df[df["brand_type"].isin(brand_type_filter)]
        return df

    import json

    snapshot = json.loads(runs_df.loc[runs_df["id"] == selected_run_id, "config_snapshot"].iloc[0] or "{}")
    active_providers = list((snapshot.get("active_providers") or {}).keys())
    st.caption(
        f"Run #{selected_run_id}: queried {len(active_providers)}/4 platforms "
        f"({', '.join(active_providers) or 'none'})."
    )

    tabs = st.tabs(
        [
            "Overview",
            "Trend",
            "By platform",
            "By prompt/category",
            "Share of voice",
            "Sentiment",
            "Citations",
            "Raw drill-down",
        ]
    )

    # --- Overview -------------------------------------------------------
    with tabs[0]:
        mention_df = apply_filters(rows_to_df(repo.mention_rate_by_brand(conn, run_id=selected_run_id)))
        owned_df = mention_df[mention_df["brand_type"] == "owned"] if not mention_df.empty else mention_df

        if owned_df.empty:
            st.info("No owned-brand data for this run/filter combination.")
        else:
            cols = st.columns(len(owned_df))
            for col, (_, row) in zip(cols, owned_df.sort_values("brand_name").iterrows()):
                col.metric(row["brand_name"], f"{row['mention_rate'] * 100:.0f}%")

            fig = px.bar(
                owned_df.sort_values("mention_rate", ascending=True),
                x="mention_rate",
                y="brand_name",
                orientation="h",
                color="brand_name",
                color_discrete_map=OWNED_BRAND_COLORS,
                labels={"mention_rate": "Mention rate", "brand_name": ""},
            )
            fig.update_layout(showlegend=False)
            fig.update_xaxes(tickformat=".0%")
            st.plotly_chart(style_fig(fig), use_container_width=True)

    # --- Trend ------------------------------------------------------------
    with tabs[1]:
        if runs_df.shape[0] < 2:
            st.info("Trend needs at least 2 runs -- this will appear automatically after your next run.")
        else:
            trend_df = apply_filters(rows_to_df(repo.trend_by_brand(conn)))
            owned_trend = trend_df[trend_df["brand_type"] == "owned"] if not trend_df.empty else trend_df
            if owned_trend.empty:
                st.info("No owned-brand data across runs for this filter combination.")
            else:
                fig = px.line(
                    owned_trend.sort_values("started_at"),
                    x="started_at",
                    y="mention_rate",
                    color="brand_name",
                    color_discrete_map=OWNED_BRAND_COLORS,
                    markers=True,
                    labels={"mention_rate": "Mention rate", "started_at": "Run started"},
                )
                fig.update_yaxes(tickformat=".0%")
                st.plotly_chart(style_fig(fig, legend_title="Brand"), use_container_width=True)

    # --- By platform --------------------------------------------------------
    with tabs[2]:
        platform_df = apply_filters(rows_to_df(repo.mentions_by_platform(conn, run_id=selected_run_id)))
        owned_platform = (
            platform_df[platform_df["brand_type"] == "owned"] if not platform_df.empty else platform_df
        )
        if owned_platform.empty:
            st.info("No data for this run/filter combination.")
        else:
            fig = px.bar(
                owned_platform,
                x="brand_name",
                y="mention_rate",
                color="platform",
                barmode="group",
                color_discrete_map=PLATFORM_COLORS,
                labels={"mention_rate": "Mention rate", "brand_name": ""},
            )
            fig.update_yaxes(tickformat=".0%")
            st.plotly_chart(style_fig(fig, legend_title="Platform"), use_container_width=True)

    # --- By prompt/category -------------------------------------------------
    with tabs[3]:
        category_df = apply_filters(rows_to_df(repo.mentions_by_category(conn, run_id=selected_run_id)))
        if category_df.empty:
            st.info("No data for this run/filter combination.")
        else:
            agg = weighted_rate(category_df, ["category", "brand_type"])
            fig = px.bar(
                agg,
                x="category",
                y="mention_rate",
                color="brand_type",
                barmode="group",
                color_discrete_map=BRAND_TYPE_COLORS,
                labels={"mention_rate": "Mention rate", "category": ""},
            )
            fig.update_yaxes(tickformat=".0%")
            st.plotly_chart(style_fig(fig, legend_title="Brand type"), use_container_width=True)

    # --- Share of voice -------------------------------------------------
    with tabs[4]:
        sov_df = apply_filters(rows_to_df(repo.mention_rate_by_brand(conn, run_id=selected_run_id)))
        if sov_df.empty:
            st.info("No data for this run/filter combination.")
        else:
            fig = px.bar(
                sov_df.sort_values("mention_rate", ascending=True),
                x="mention_rate",
                y="brand_name",
                orientation="h",
                color="brand_type",
                color_discrete_map=BRAND_TYPE_COLORS,
                labels={"mention_rate": "Mention rate", "brand_name": ""},
            )
            fig.update_xaxes(tickformat=".0%")
            st.plotly_chart(style_fig(fig, legend_title="Brand type"), use_container_width=True)

    # --- Sentiment ------------------------------------------------------
    with tabs[5]:
        sentiment_df = apply_filters_sentiment(
            rows_to_df(repo.sentiment_summary(conn, run_id=selected_run_id)), brand_type_filter, conn
        )
        if sentiment_df.empty:
            st.info(
                "No sentiment data for this run/filter combination -- sentiment "
                "classification only runs when ANTHROPIC_API_KEY is set."
            )
        else:
            sentiment_df["sentiment_label"] = sentiment_df["sentiment_label"].fillna("unknown")
            fig = px.bar(
                sentiment_df,
                x="brand_name",
                y="count",
                color="sentiment_label",
                barmode="stack",
                color_discrete_map=SENTIMENT_COLORS,
                category_orders={"sentiment_label": ["positive", "neutral", "negative", "unknown"]},
                labels={"count": "Mentions", "brand_name": ""},
            )
            st.plotly_chart(style_fig(fig, legend_title="Sentiment"), use_container_width=True)

    # --- Citations --------------------------------------------------------
    with tabs[6]:
        st.caption(
            "Perplexity is the only provider that returns real web citations; "
            "other platforms' citation rates reflect domain names mentioned inline in the response text."
        )
        citation_df = apply_filters(rows_to_df(repo.citation_summary(conn, run_id=selected_run_id)))
        if citation_df.empty:
            st.info("No citation data for this run/filter combination.")
        else:
            citation_df["citation_rate"] = (citation_df["cited_count"] / citation_df["mention_count"]).round(4)
            fig = px.bar(
                citation_df,
                x="brand_name",
                y="citation_rate",
                color="platform",
                barmode="group",
                color_discrete_map=PLATFORM_COLORS,
                labels={"citation_rate": "Citation rate", "brand_name": ""},
            )
            fig.update_yaxes(tickformat=".0%")
            st.plotly_chart(style_fig(fig, legend_title="Platform"), use_container_width=True)

    # --- Raw drill-down ---------------------------------------------------
    with tabs[7]:
        review_choice = st.radio("Show", ["All", "Needs review only", "Reviewed only"], horizontal=True)
        needs_review = {"All": None, "Needs review only": True, "Reviewed only": False}[review_choice]

        responses = repo.raw_responses(conn, run_id=selected_run_id, needs_review=needs_review)
        responses = [r for r in responses if r["platform"] in platform_filter]

        if not responses:
            st.info("No responses match the current filters.")
        for response in responses:
            title = f"[{response['platform']}] {response['prompt_text']}"
            if response["error"]:
                title += "  -- ERROR"
            with st.expander(title):
                st.write(f"**Model:** {response['model_name']}  |  **Latency:** {response['latency_ms']} ms")
                if response["error"]:
                    st.error(response["error"])
                else:
                    st.write(response["raw_text"])
                    mentions = repo.mentions_for_response(conn, response["id"])
                    mentions_df = apply_filters(rows_to_df(mentions))
                    if not mentions_df.empty:
                        st.dataframe(
                            mentions_df[
                                [
                                    "brand_name",
                                    "brand_type",
                                    "mentioned",
                                    "position_rank",
                                    "sentiment_label",
                                    "domain_cited",
                                    "needs_review",
                                    "matched_snippet",
                                ]
                            ],
                            use_container_width=True,
                        )


def apply_filters_sentiment(df: pd.DataFrame, brand_type_filter: list[str], conn) -> pd.DataFrame:
    """sentiment_summary() doesn't join brand_type -- fetch it separately and filter."""
    if df.empty:
        return df
    brands_df = rows_to_df(repo.get_active_brands(conn))[["name", "brand_type"]].rename(
        columns={"name": "brand_name"}
    )
    merged = df.merge(brands_df, on="brand_name", how="left")
    return merged[merged["brand_type"].isin(brand_type_filter)]


if __name__ == "__main__":
    main()
