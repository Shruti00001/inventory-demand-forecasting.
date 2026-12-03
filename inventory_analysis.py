"""
Inventory Analysis on Kaggle "Store Item Demand Forecasting Challenge" (train.csv)
Columns used: date, store, item, sales.

Steps: ABC analysis -> demand forecast (2 methods, backtested) -> safety stock
       -> reorder point -> inventory policy backtest (with vs without safety stock).

Usage:  python inventory_analysis.py train.csv [output_folder]

ASSUMPTIONS (dataset has no lead time / cost / stock columns):
  - Supplier lead time per item is ASSUMED, random 5-30 days (seeded).
  - ABC uses sales VOLUME (units), not value, because there is no price.
  - Demand is aggregated across all 10 stores = one central warehouse view.
"""
import sys
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

CSV_PATH = sys.argv[1] if len(sys.argv) > 1 else "train.csv"
OUT = sys.argv[2] if len(sys.argv) > 2 else "."
Z = 1.65                 # 95% service level
LEAD_MIN, LEAD_MAX = 5, 30
ORDER_DAYS = 30          # each order covers ~30 days of demand
SEED = 42

# ------------------------------------------------------------ 1. LOAD
df = pd.read_csv(CSV_PATH, parse_dates=["date"])
daily = df.pivot_table(index="date", columns="item", values="sales", aggfunc="sum")
daily = daily.reindex(pd.date_range(daily.index.min(), daily.index.max())).fillna(0)
print(f"{len(df):,} rows | {df['store'].nunique()} stores | {daily.shape[1]} items | "
      f"{daily.index.min():%Y-%m-%d} to {daily.index.max():%Y-%m-%d}")

rng = np.random.default_rng(SEED)
res = pd.DataFrame({"lead_time_assumed": rng.integers(LEAD_MIN, LEAD_MAX + 1, daily.shape[1])},
                   index=daily.columns)

# ------------------------------------------------------------ 2. ABC (by units)
last_year = daily.tail(365)
res["annual_units"] = last_year.sum()
res = res.sort_values("annual_units", ascending=False)
res["cum_pct"] = res["annual_units"].cumsum() / res["annual_units"].sum() * 100
res["abc_class"] = np.where(res["cum_pct"] <= 80, "A", np.where(res["cum_pct"] <= 95, "B", "C"))

# ------------------------------------------------------------ 3. FORECAST (2 methods, backtested)
monthly = daily.resample("MS").sum()
r12 = monthly.rolling(12).sum()

# Method A: average of previous 3 months
predA = monthly.rolling(3).mean().shift(1)
# Method B: same month last year x year-on-year growth
predB = monthly.shift(12) * (r12.shift(1) / r12.shift(13))


def wape(pred):
    a, p = monthly.tail(12), pred.tail(12)
    return (a - p).abs().sum().sum() / a.sum().sum()


wA, wB = wape(predA), wape(predB)
print(f"Backtest WAPE (last 12 months): 3-month avg = {wA:.1%} | seasonal x growth = {wB:.1%}")

fut_idx = pd.date_range(monthly.index[-1] + pd.offsets.MonthBegin(1), periods=3, freq="MS")
growth = r12.iloc[-1] / r12.iloc[-13]
futA = pd.DataFrame([monthly.tail(3).mean()] * 3, index=fut_idx)
futB = pd.DataFrame([monthly.loc[d - pd.DateOffset(years=1)] * growth for d in fut_idx], index=fut_idx)
best = "seasonal x growth" if wB < wA else "3-month avg"
fut = futB if wB < wA else futA
print(f"Using: {best}")
res["forecast_next_3m"] = fut.sum()

# ------------------------------------------------------------ 4. SAFETY STOCK + ROP (current)
res["avg_daily_demand"] = last_year.mean()
res["std_daily_demand"] = last_year.std()
res["safety_stock"] = (Z * res["std_daily_demand"] * np.sqrt(res["lead_time_assumed"])).round()
res["reorder_point"] = (res["avg_daily_demand"] * res["lead_time_assumed"] + res["safety_stock"]).round()

# ------------------------------------------------------------ 5. POLICY BACKTEST
# Parameters learned from the year BEFORE the test year, tested on the last 365 days.
hist, test = daily.iloc[-730:-365], daily.iloc[-365:]


def simulate(demand, lead, rop, up_to):
    stock, pipe, served, total, out_days = up_to, [], 0, 0, 0
    for t, d in enumerate(demand):
        stock += sum(q for a, q in pipe if a == t)
        pipe = [(a, q) for a, q in pipe if a != t]
        sold = min(stock, d)
        stock -= sold; served += sold; total += d
        out_days += sold < d
        ip = stock + sum(q for _, q in pipe)
        if ip <= rop:
            pipe.append((t + lead, up_to - ip))
    return served / total, out_days / len(demand)


rows = []
for it in res.index:
    L = int(res.loc[it, "lead_time_assumed"])
    mu, sd = hist[it].mean(), hist[it].std()
    ss = Z * sd * np.sqrt(L)
    for name, rop in [("without_safety_stock", mu * L), ("with_safety_stock", mu * L + ss)]:
        fr, so = simulate(test[it].values, L, rop, rop + ORDER_DAYS * mu)
        rows.append({"item": it, "policy": name, "fill_rate": fr, "stockout_day_pct": so})
bt = pd.DataFrame(rows)
bt_sum = bt.groupby("policy")[["fill_rate", "stockout_day_pct"]].mean()
print("\nPolicy backtest on last 365 days (average across items):")
print((bt_sum * 100).round(1).to_string())

# ------------------------------------------------------------ 6. OUTPUT
res = res.round(2)
res.reset_index().rename(columns={"index": "item"}).to_csv(f"{OUT}/inventory_results.csv", index=False)
assump = pd.DataFrame({"assumption": [
    f"Lead time per item assumed random {LEAD_MIN}-{LEAD_MAX} days (dataset has none)",
    "ABC based on sales units (dataset has no price/cost)",
    "Demand summed across 10 stores = central warehouse view",
    f"Service level Z = {Z} (95%)", f"Order size = {ORDER_DAYS} days of average demand",
    "Stockouts = lost sales (no backorders)"]})
with pd.ExcelWriter(f"{OUT}/inventory_results.xlsx") as xw:
    res.reset_index().rename(columns={"index": "item"}).to_excel(xw, sheet_name="Item Analysis", index=False)
    res.groupby("abc_class").agg(items=("annual_units", "size"), units=("annual_units", "sum")
                                 ).to_excel(xw, sheet_name="ABC Summary")
    monthly.to_excel(xw, sheet_name="Monthly Demand")
    fut.to_excel(xw, sheet_name="Forecast Next 3M")
    bt.round(4).to_excel(xw, sheet_name="Policy Backtest", index=False)
    assump.to_excel(xw, sheet_name="Assumptions", index=False)

# Chart 1: Pareto
fig, ax = plt.subplots(figsize=(9, 4.5))
ax.bar(range(len(res)), res["annual_units"], color="#1f4e79"); ax.set_ylabel("Units sold (last 365 days)")
ax2 = ax.twinx(); ax2.plot(range(len(res)), res["cum_pct"], color="#e07b00")
ax2.axhline(80, ls="--", color="grey"); ax2.axhline(95, ls="--", color="grey"); ax2.set_ylabel("Cumulative %")
ax.set_xlabel("Items (ranked)"); ax.set_title("ABC Pareto by sales volume")
fig.tight_layout(); fig.savefig(f"{OUT}/abc_pareto.png", dpi=150); plt.close(fig)

# Chart 2: demand + forecast
tot = monthly.sum(axis=1)
fig, ax = plt.subplots(figsize=(9, 4.5))
ax.plot(tot.index, tot.values, color="#1f4e79", label="Actual")
ax.plot(fut_idx, fut.sum(axis=1).values, "o--", color="#e07b00", label=f"Forecast ({best})")
ax.set_title("Total monthly demand and 3-month forecast"); ax.legend()
fig.tight_layout(); fig.savefig(f"{OUT}/demand_forecast.png", dpi=150); plt.close(fig)

# Chart 3: policy backtest
fig, ax = plt.subplots(figsize=(6, 4))
vals = (bt_sum["fill_rate"] * 100).reindex(["without_safety_stock", "with_safety_stock"])
ax.bar(["Without\nsafety stock", "With\nsafety stock"], vals.values, color=["#999999", "#1f4e79"])
for i, v in enumerate(vals.values):
    ax.text(i, v + 0.2, f"{v:.1f}%", ha="center")
ax.set_ylim(80, 101); ax.set_ylabel("Fill rate %"); ax.set_title("Backtest: last 365 days")
fig.tight_layout(); fig.savefig(f"{OUT}/policy_backtest.png", dpi=150); plt.close(fig)

# ------------------------------------------------------------ 7. KEY FINDINGS
a = res[res.abc_class == "A"]
print(f"\nA-class: {len(a)} of {len(res)} items = {a['annual_units'].sum()/res['annual_units'].sum():.0%} of volume")
print(f"Total safety stock: {res['safety_stock'].sum():,.0f} units")
