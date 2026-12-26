# olist-revenue-sla-intelligence
CartShield AI: End-to-end e-commerce analytics &amp; AI platform on the Olist dataset. Combines a DuckDB/SQL star schema and Power BI KPI dashboards with XGBoost + SHAP low-review risk prediction and a LangGraph/FAISS RAG copilot for proactive retention actions.


# Olist Revenue & SLA Intelligence Command Center

An end-to-end Power BI analytics project built on the **Olist Brazilian E-Commerce dataset** to monitor Gross Merchandise Value (GMV), track delivery SLA reliability, pinpoint seller-level operational bottlenecks, and prioritize high-risk orders for proactive escalation.

## Key Metrics at a Glance
* **Total GMV:** 13.59M
* **Delivered Orders:** 96K
* **Average Order Value (AOV):** 165.93
* **Late Delivery Rate:** 8.11% (~8K late orders)
* **Avg Delivery Time:** 12.50 days (8.87 avg delay days for late orders)
* **Avg Review Score:** 4.09 / 5.0
* **Freight-to-Price Ratio:** 16.57%
* **Risk Queue Scope:** 19K scored orders (~1K High Risk, 0.46 avg risk score)

## Data Model & Architecture
Designed as a clean **star schema** centered on `fact_orders`:
* **Fact & Operational Tables:** `fact_orders`, `fact_order_items`, `risk_queue`
* **Dimension Tables:** `dim_date`, `dim_customers`, `dim_products`, `dim_sellers`
* **Key Modeling Fix:** Removed an ambiguous direct path between `fact_order_items` and `dim_customers`, activated `dim_date` for chronological trend analysis, and enabled **Both** cross-filter direction between `fact_order_items` and `fact_orders` (`order_id`) so `dim_sellers` filters order-level KPIs accurately.

## Report Pages
1. **Executive Overview**
   * High-level KPI strip (GMV, Delivered Orders, AOV, Late Delivery Rate %, Avg Review Score).
   * Monthly GMV vs. Late Delivery Rate % trend across 2016–2018.
   * Revenue breakdowns by customer state and English product category, plus a delivery performance split (*Early*, *Late*, *In Transit / Pending*).
2. **Seller SLA & Delivery Bottlenecks**
   * Operational KPIs (Late Orders, Avg Delivery Days, Avg Delay Days, Freight-to-Price Ratio).
   * Seller scatter plot mapping Late Delivery Rate % vs. Avg Review Score (sized by GMV).
   * Regional delivery time comparison across Brazilian macro-regions and a sortable seller-level drilldown table.
3. **AI Risk & Escalation Queue**
   * Risk KPIs (Total Risk Orders, High Risk Orders, Avg Risk Score, Avg Review Score) with an interactive `risk_tier` slicer.
   * Order volume distribution by risk tier (*High*, *Medium*, *Low*) and average risk score by seller state.
   * Actionable escalation table sorted descending by `risk_score`, highlighting `order_id`, `risk_tier`, origin/destination states, distance (km), estimated delivery days, freight-to-price ratio, and low-review flags.





   ## Screenshots

# Olist Revenue & SLA Intelligence Command Center

An end-to-end Power BI analytics project built on the **Olist Brazilian E-Commerce dataset** to monitor Gross Merchandise Value (GMV), track delivery SLA reliability, pinpoint seller-level operational bottlenecks, and prioritize high-risk orders for proactive escalation.

## Key Metrics at a Glance
* **Total GMV:** 13.59M
* **Delivered Orders:** 96K
* **Average Order Value (AOV):** 165.93
* **Late Delivery Rate:** 8.11% (~8K late orders)
* **Avg Delivery Time:** 12.50 days (8.87 avg delay days for late orders)
* **Avg Review Score:** 4.09 / 5.0
* **Freight-to-Price Ratio:** 16.57%
* **Risk Queue Scope:** 19K scored orders (~1K High Risk, 0.46 avg risk score)

## Data Model & Architecture
Designed as a **star schema** centered on `fact_orders`:
* **Fact & Operational Tables:** `fact_orders`, `fact_order_items`, `risk_queue`
* **Dimension Tables:** `dim_date`, `dim_customers`, `dim_products`, `dim_sellers`
* **Key Modeling Fix:** Removed an ambiguous direct relationship between `fact_order_items` and `dim_customers`, activated `dim_date` for chronological trend analysis, and enabled **Both** cross-filter direction between `fact_order_items` and `fact_orders` (`order_id`) so `dim_sellers` filters order-level KPIs accurately.

## Screenshots

### 1. Executive Overview
![Executive Overview Dashboard](images/01_executive_overview.png)
*Tracks Total GMV (13.59M), Delivered Orders (96K), AOV (165.93), Late Delivery Rate (8.11%), Avg Review Score (4.09), monthly GMV vs. late rate trends (2016–2018), state and product category breakdowns, and delivery performance split (Early: 89K / 91.88%, Late: 8K / 8.11%).*

### 2. Seller SLA & Delivery Bottlenecks
![Seller SLA & Delivery Bottlenecks Dashboard](images/02_seller_sla_bottlenecks.png)
*Highlights Late Orders (8K), Avg Delivery Days (12.50), Avg Delay Days (8.87), Freight-to-Price Ratio (16.57%), a seller scatter plot (Late Delivery Rate % vs. Avg Review Score, sized by GMV), regional delivery comparisons across macro-regions, and a seller-level breakdown table.*

### 3. AI Risk & Escalation Queue
![AI Risk & Escalation Queue Dashboard](images/03_ai_risk_escalation_queue.png)
*Monitors 19K scored orders (~1K High Risk, 0.46 avg risk score, 4.09 avg review score) with an interactive `risk_tier` slicer, order volume by risk tier, average risk score by seller state, and a priority-sorted escalation table.*

## Tech Stack
* **BI & Visualization:** Power BI Desktop (`olist_revenue_sla_command_center.pbix`)
* **Modeling & Calculations:** Star Schema, DAX

## Author
* **Abhishek Soni** — [GitHub](https://github.com/nabhi0507-dev) | [LinkedIn](https://www.linkedin.com/in/abhishek-soni-572611455/) | [Portfolio](https://incomparable-otter-9e9957.netlify.app)
