# Inventory Demand Forecasting & Reorder Point Analysis

Python project that answers one inventory question: **how much stock should each item carry, and when should it be reordered?**

It covers ABC classification, demand forecasting (with a backtest), safety stock, reorder points, and a simulation that tests whether the safety-stock policy actually reduces stockouts.

## Dataset

[Kaggle: Store Item Demand Forecasting Challenge](https://www.kaggle.com/c/demand-forecasting-kernels-only/data) (`train.csv`)

- 913,000 daily sales records, 10 stores x 50 items, 2013-01-01 to 2017-12-31
- Columns: `date`, `store`, `item`, `sales`
- Demand is summed across the 10 stores, so the analysis is a **central warehouse view** of 50 items.

## Method

| Step | What was done |
|---|---|
| 1. ABC analysis | Items ranked by units sold in the last 365 days. A = top 80% of volume, B = next 15%, C = last 5%. |
| 2. Demand forecast | Two methods compared on a 12-month backtest: (a) average of previous 3 months, (b) same month last year x year-on-year growth. The better one is used for the next 3 months. |
| 3. Safety stock | `Z x std(daily demand) x sqrt(lead time)`, with Z = 1.65 (95% service level). |
| 4. Reorder point | `avg daily demand x lead time + safety stock` |
| 5. Policy backtest | Parameters learned from 2016, tested on 2017: a (s, S) reorder policy **with vs without** safety stock, measuring fill rate and stockout days. |

## Key results

- **Forecast accuracy:** seasonal x growth method had a WAPE of **2.6%**, compared to **17.4%** for the 3-month average. The data has strong seasonality (summer peak), which a simple moving average lags behind.
- **Safety stock impact (2017 backtest):**

  | Policy | Fill rate | Stockout days |
  |---|---|---|
  | Without safety stock | 95.1% | 5.3% |
  | With safety stock | 97.6% | 2.8% |

- **ABC:** 31 of 50 items make up 79% of volume. Item volumes in this dataset are fairly even, so the A/B/C split is less sharp than in a typical retail catalogue.
- Total recommended safety stock across all items: about 46,500 units.

### Charts

![ABC Pareto](abc_pareto.png)
![Demand and forecast](demand_forecast.png)
![Policy backtest](policy_backtest.png)

## Assumptions and limitations

Please read these before using the numbers:

- **Lead time is assumed**, not real. The dataset has none, so each item gets a random lead time of 5-30 days (fixed seed). Safety stock and reorder points depend directly on this.
- **ABC is by units, not value**, because the dataset has no price or cost.
- **Stockouts are treated as lost sales** (no backorders). Each order covers about 30 days of average demand.
- **Aggregating 10 stores makes demand smoother**, so forecast error is lower than it would be at store level. A store-item level version would be a natural next step.
- There is no real stock-on-hand data, so the project does not produce a "reorder now" list for live inventory.

## Files

| File | Description |
|---|---|
| `inventory_analysis.py` | Full analysis script |
| `inventory_results.xlsx` | Item-wise results, monthly demand, forecast, backtest, assumptions |
| `inventory_results.csv` | Item-level table (used for the Power BI dashboard) |
| `abc_pareto.png`, `demand_forecast.png`, `policy_backtest.png` | Charts |

## How to run

```bash
pip install pandas numpy matplotlib openpyxl
python inventory_analysis.py train.csv .
```

Download `train.csv` from the Kaggle link above and place it in the same folder.

## Tools

Python (pandas, NumPy, matplotlib), Excel, Power BI

---

**Author:** Shruti Mishra | [LinkedIn](https://linkedin.com/in/shrutimishra-dataanalyst)
