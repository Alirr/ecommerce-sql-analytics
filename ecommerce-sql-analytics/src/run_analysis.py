"""Run every query in sql/, save result tables, draw charts and write reports/REPORT.md.

Usage:
    python src/build_db.py       # once, creates data/shop.db
    python src/run_analysis.py
"""
import sqlite3
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from build_db import DB_PATH, build

ROOT = Path(__file__).resolve().parents[1]
SQL_DIR = ROOT / "sql"
REPORTS = ROOT / "reports"
TABLES = REPORTS / "tables"
FIGS = REPORTS / "figures"

TEAL, GREY, RED = "#2a9d8f", "#9aa5b1", "#e76f51"


def md_table(df: pd.DataFrame) -> str:
    def fmt(v):
        if isinstance(v, float):
            return f"{v:,.1f}" if abs(v) < 1000 else f"{v:,.0f}"
        if isinstance(v, (int, np.integer)):
            return f"{v:,}"
        return str(v)

    header = "| " + " | ".join(df.columns) + " |"
    sep = "|" + "|".join("---" for _ in df.columns) + "|"
    rows = ["| " + " | ".join(fmt(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join([header, sep, *rows])


def run_queries(conn) -> dict:
    results = {}
    for path in sorted(SQL_DIR.glob("*.sql")):
        df = pd.read_sql_query(path.read_text(), conn)
        df.to_csv(TABLES / f"{path.stem}.csv", index=False)
        results[path.stem] = df
        print(f"{path.name:<40} -> {len(df):>4} rows")
    return results


def chart_revenue(df):
    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.bar(df["month"], df["revenue"] / 1e6, color=TEAL, alpha=0.85, label="Monthly revenue")
    ax.plot(df["month"], df["revenue_3m_moving_avg"] / 1e6, color="#264653", lw=2, label="3-month moving average")
    ax.set_ylabel("Revenue (million BDT)")
    ax.set_title("Delivered revenue by month")
    ax.set_xticks(range(0, len(df), 2))
    ax.set_xticklabels(df["month"].iloc[::2], rotation=45, ha="right")
    ax.legend(frameon=False)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout(); fig.savefig(FIGS / "monthly_revenue.png", dpi=150); plt.close(fig)


def chart_cohorts(df):
    sub = df[df["month_index"] <= 9]
    pivot = sub.pivot(index="cohort", columns="month_index", values="retention_pct")
    sizes = sub.drop_duplicates("cohort").set_index("cohort")["cohort_size"]
    pivot = pivot[sizes[pivot.index] >= 30]  # hide tiny cohorts, they are noise
    fig, ax = plt.subplots(figsize=(9, 7))
    im = ax.imshow(pivot.to_numpy(), cmap="YlGnBu", vmin=0, vmax=60, aspect="auto")
    ax.set_xticks(range(pivot.shape[1])); ax.set_xticklabels(pivot.columns)
    ax.set_yticks(range(pivot.shape[0])); ax.set_yticklabels(pivot.index)
    for i in range(pivot.shape[0]):
        for j in range(pivot.shape[1]):
            v = pivot.iat[i, j]
            if not np.isnan(v):
                ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=8,
                        color="white" if v > 35 else "black")
    ax.set_xlabel("Months since first purchase"); ax.set_ylabel("Cohort (first purchase month)")
    ax.set_title("Customer retention by cohort (% still buying)")
    fig.colorbar(im, ax=ax, label="Retention %")
    fig.tight_layout(); fig.savefig(FIGS / "cohort_retention.png", dpi=150); plt.close(fig)


def chart_rfm(df):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
    d = df.sort_values("pct_revenue")
    axes[0].barh(d["segment"], d["pct_customers"], color=GREY)
    axes[0].set_title("Share of customers (%)")
    axes[1].barh(d["segment"], d["pct_revenue"], color=TEAL)
    axes[1].set_title("Share of revenue (%)")
    for ax in axes:
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    fig.suptitle("RFM segments: who drives revenue")
    fig.tight_layout(); fig.savefig(FIGS / "rfm_segments.png", dpi=150); plt.close(fig)


def chart_channels(df):
    d = df.sort_values("revenue_per_customer")
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.barh(d["channel"], d["revenue_per_customer"], color=TEAL)
    ax.set_xlabel("Revenue per acquired customer (BDT)")
    ax.set_title("Which channels bring valuable customers?")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout(); fig.savefig(FIGS / "channel_value.png", dpi=150); plt.close(fig)


def headlines(r: dict, conn) -> list[str]:
    rev, rfm, ch, coh, pairs = (r["01_monthly_revenue_growth"], r["03_rfm_segmentation"],
                                r["05_channel_performance"], r["04_cohort_retention"],
                                r["06_frequently_bought_together"])
    totals = pd.read_sql_query(
        "SELECT COUNT(*) AS orders, COUNT(DISTINCT customer_id) AS buyers, SUM(revenue) AS revenue "
        "FROM order_totals WHERE status = 'delivered'", conn).iloc[0]
    peak = rev.loc[rev["revenue"].idxmax()]
    champs = rfm[rfm["segment"] == "Champions"]
    best, worst = ch.iloc[0], ch.iloc[-1]
    big = coh[coh["cohort_size"] >= 30]
    ret = {m: big[big["month_index"] == m]["retention_pct"].mean() for m in (1, 3, 6)}
    top_pair = pairs.iloc[0]
    out = [
        f"**Scale:** {int(totals.orders):,} delivered orders from {int(totals.buyers):,} buying customers, "
        f"BDT {totals.revenue / 1e6:,.1f}M in revenue.",
        f"**Peak month:** {peak['month']} had the highest revenue at BDT {peak['revenue'] / 1e6:,.1f}M.",
        f"**Retention:** on average {ret[1]:.0f}% of a cohort buys again in month 1, {ret[3]:.0f}% in month 3 "
        f"and {ret[6]:.0f}% in month 6 (cohorts of 30+ customers).",
        f"**Channels:** {best['channel']} customers are worth the most (BDT {best['revenue_per_customer']:,.0f} each) "
        f"versus {worst['channel']} at BDT {worst['revenue_per_customer']:,.0f}.",
    ]
    if len(champs):
        c = champs.iloc[0]
        out.append(f"**Best customers:** 'Champions' are {c['pct_customers']:.0f}% of customers "
                   f"but {c['pct_revenue']:.0f}% of revenue.")
    out.append(f"**Cross-sell:** the most common pair is {top_pair['product_a']} + {top_pair['product_b']} "
               f"({int(top_pair['orders_together'])} orders together).")
    return out


def write_report(r: dict, lines: list[str]) -> None:
    titles = {
        "01_monthly_revenue_growth": "Monthly revenue and growth",
        "02_top_products_by_category": "Top 3 products per category by gross profit",
        "03_rfm_segmentation": "RFM customer segments",
        "05_channel_performance": "Acquisition channel performance",
        "06_frequently_bought_together": "Products frequently bought together",
    }
    parts = ["# E-commerce analytics report", "",
             "Generated by `src/run_analysis.py` from `data/shop.db`. Revenue counts delivered orders only.",
             "", "## Headlines", "", *[f"- {line}" for line in lines], ""]
    figs = {"01_monthly_revenue_growth": "monthly_revenue.png", "03_rfm_segmentation": "rfm_segments.png",
            "05_channel_performance": "channel_value.png"}
    for key, title in titles.items():
        parts += [f"## {title}", ""]
        if key in figs:
            parts += [f"![{title}](figures/{figs[key]})", ""]
        parts += [md_table(r[key]), ""]
    parts += ["## Cohort retention", "", "![Cohort retention](figures/cohort_retention.png)", "",
              "Full table: `reports/tables/04_cohort_retention.csv`", ""]
    (REPORTS / "REPORT.md").write_text("\n".join(parts))


def main() -> None:
    TABLES.mkdir(parents=True, exist_ok=True)
    FIGS.mkdir(parents=True, exist_ok=True)
    if not DB_PATH.exists():
        build()
    with sqlite3.connect(DB_PATH) as conn:
        results = run_queries(conn)
        chart_revenue(results["01_monthly_revenue_growth"])
        chart_cohorts(results["04_cohort_retention"])
        chart_rfm(results["03_rfm_segmentation"])
        chart_channels(results["05_channel_performance"])
        lines = headlines(results, conn)
    write_report(results, lines)
    print("\nHeadlines")
    for line in lines:
        print(" -", line.replace("**", ""))
    print(f"\nReport written to {REPORTS / 'REPORT.md'}")


if __name__ == "__main__":
    main()
