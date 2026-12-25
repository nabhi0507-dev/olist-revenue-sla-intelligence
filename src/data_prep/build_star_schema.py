from pathlib import Path
import sys
import duckdb

# Paths relative to project root
PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
DB_PATH = PROCESSED_DIR / "olist_warehouse.duckdb"

REQUIRED_FILES = [
    "olist_orders_dataset.csv",
    "olist_order_items_dataset.csv",
    "olist_order_payments_dataset.csv",
    "olist_order_reviews_dataset.csv",
    "olist_customers_dataset.csv",
    "olist_sellers_dataset.csv",
    "olist_products_dataset.csv",
    "olist_geolocation_dataset.csv",
    "product_category_name_translation.csv",
]


def verify_raw_files() -> None:
    """Check that all 9 Olist CSV files are present in data/raw/."""
    missing = [f for f in REQUIRED_FILES if not (RAW_DIR / f).exists()]
    if missing:
        print("Missing required CSV files in data/raw/:")
        for f in missing:
            print(f"  - {f}")
        sys.exit(1)
    print(f"Verified all {len(REQUIRED_FILES)} CSV files in {RAW_DIR}\n")


def build_star_schema() -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH))

    # Helper to format Windows paths safely for DuckDB SQL
    def csv_path(filename: str) -> str:
        return (RAW_DIR / filename).as_posix()

    print("1. Loading raw staging tables into DuckDB...")
    con.execute(f"""
        CREATE OR REPLACE VIEW stg_orders AS
        SELECT * FROM read_csv_auto('{csv_path("olist_orders_dataset.csv")}');

        CREATE OR REPLACE VIEW stg_items AS
        SELECT * FROM read_csv_auto('{csv_path("olist_order_items_dataset.csv")}');

        CREATE OR REPLACE VIEW stg_payments AS
        SELECT * FROM read_csv_auto('{csv_path("olist_order_payments_dataset.csv")}');

        CREATE OR REPLACE VIEW stg_reviews AS
        SELECT * FROM read_csv_auto('{csv_path("olist_order_reviews_dataset.csv")}');

        CREATE OR REPLACE VIEW stg_customers AS
        SELECT * FROM read_csv_auto('{csv_path("olist_customers_dataset.csv")}');

        CREATE OR REPLACE VIEW stg_sellers AS
        SELECT * FROM read_csv_auto('{csv_path("olist_sellers_dataset.csv")}');

        CREATE OR REPLACE VIEW stg_products AS
        SELECT * FROM read_csv_auto('{csv_path("olist_products_dataset.csv")}');

        CREATE OR REPLACE VIEW stg_geo AS
        SELECT * FROM read_csv_auto('{csv_path("olist_geolocation_dataset.csv")}');

        CREATE OR REPLACE VIEW stg_cat_trans AS
        SELECT * FROM read_csv_auto('{csv_path("product_category_name_translation.csv")}');
    """)

    # Print raw row counts for verification
    for name in [
        "stg_orders", "stg_items", "stg_payments", "stg_reviews",
        "stg_customers", "stg_sellers", "stg_products", "stg_geo", "stg_cat_trans",
    ]:
        count = con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
        print(f"  {name:<15}: {count:>10,} rows")

    print("\n2. Building Dimension tables...")

    # Deduplicate ~1M geolocation rows to 1 avg lat/lng per zip_code_prefix
    con.execute("""
        CREATE OR REPLACE TEMP TABLE geo_dedup AS
        SELECT
            geolocation_zip_code_prefix AS zip_code_prefix,
            AVG(geolocation_lat) AS avg_lat,
            AVG(geolocation_lng) AS avg_lng
        FROM stg_geo
        GROUP BY geolocation_zip_code_prefix;
    """)

    # dim_customers
    con.execute("""
        CREATE OR REPLACE TABLE dim_customers AS
        SELECT
            c.customer_id,
            c.customer_unique_id,
            c.customer_zip_code_prefix,
            c.customer_city,
            c.customer_state,
            CASE
                WHEN c.customer_state IN ('SP', 'RJ', 'MG', 'ES') THEN 'Southeast'
                WHEN c.customer_state IN ('PR', 'SC', 'RS') THEN 'South'
                WHEN c.customer_state IN ('DF', 'GO', 'MT', 'MS') THEN 'Center-West'
                WHEN c.customer_state IN ('BA', 'PE', 'CE', 'RN', 'PB', 'AL', 'SE', 'PI', 'MA') THEN 'Northeast'
                ELSE 'North'
            END AS customer_macro_region,
            g.avg_lat,
            g.avg_lng
        FROM stg_customers c
        LEFT JOIN geo_dedup g
            ON c.customer_zip_code_prefix = g.zip_code_prefix;
    """)

    # dim_sellers
    con.execute("""
        CREATE OR REPLACE TABLE dim_sellers AS
        SELECT
            s.seller_id,
            s.seller_zip_code_prefix,
            s.seller_city,
            s.seller_state,
            CASE
                WHEN s.seller_state IN ('SP', 'RJ', 'MG', 'ES') THEN 'Southeast'
                WHEN s.seller_state IN ('PR', 'SC', 'RS') THEN 'South'
                WHEN s.seller_state IN ('DF', 'GO', 'MT', 'MS') THEN 'Center-West'
                WHEN s.seller_state IN ('BA', 'PE', 'CE', 'RN', 'PB', 'AL', 'SE', 'PI', 'MA') THEN 'Northeast'
                ELSE 'North'
            END AS seller_macro_region,
            g.avg_lat,
            g.avg_lng
        FROM stg_sellers s
        LEFT JOIN geo_dedup g
            ON s.seller_zip_code_prefix = g.zip_code_prefix;
    """)

    # dim_products
    con.execute("""
        CREATE OR REPLACE TABLE dim_products AS
        SELECT
            p.product_id,
            COALESCE(t.product_category_name_english, p.product_category_name, 'unknown') AS product_category_name_english,
            p.product_name_lenght AS product_name_length,
            p.product_description_lenght AS product_description_length,
            p.product_photos_qty,
            p.product_weight_g,
            p.product_length_cm,
            p.product_height_cm,
            p.product_width_cm,
            (p.product_length_cm * p.product_height_cm * p.product_width_cm) AS product_volume_cm3
        FROM stg_products p
        LEFT JOIN stg_cat_trans t
            ON p.product_category_name = t.product_category_name;
    """)

    # dim_date (covers full purchase/delivery range)
    con.execute("""
        CREATE OR REPLACE TABLE dim_date AS
        WITH bounds AS (
            SELECT
                CAST(MIN(order_purchase_timestamp) AS DATE) AS min_dt,
                CAST(MAX(order_estimated_delivery_date) AS DATE) AS max_dt
            FROM stg_orders
        ),
        series AS (
            SELECT UNNEST(GENERATE_SERIES(min_dt, max_dt, INTERVAL 1 DAY))::DATE AS full_date
            FROM bounds
        )
        SELECT
            CAST(STRFTIME(full_date, '%Y%m%d') AS INTEGER) AS date_key,
            full_date,
            YEAR(full_date) AS year,
            QUARTER(full_date) AS quarter,
            MONTH(full_date) AS month,
            STRFTIME(full_date, '%b') AS month_name,
            WEEKOFYEAR(full_date) AS week_of_year,
            DAYOFWEEK(full_date) AS day_of_week,
            CASE WHEN DAYOFWEEK(full_date) IN (0, 6) THEN 1 ELSE 0 END AS is_weekend
        FROM series;
    """)

    print("3. Building Fact tables...")

    # fact_order_items (grain: order_id + order_item_id)
    con.execute("""
        CREATE OR REPLACE TABLE fact_order_items AS
        SELECT
            i.order_id,
            i.order_item_id,
            i.product_id,
            i.seller_id,
            o.customer_id,
            CAST(STRFTIME(CAST(i.shipping_limit_date AS DATE), '%Y%m%d') AS INTEGER) AS shipping_limit_date_key,
            i.price,
            i.freight_value,
            (i.price + i.freight_value) AS item_total_value,
            CASE WHEN i.price > 0 THEN ROUND(i.freight_value / i.price, 4) ELSE NULL END AS freight_to_price_ratio
        FROM stg_items i
        INNER JOIN stg_orders o
            ON i.order_id = o.order_id;
    """)

    # fact_orders (grain: 1 row per order_id, pre-aggregated to prevent fan-out)
    con.execute("""
        CREATE OR REPLACE TABLE fact_orders AS
        WITH items_agg AS (
            SELECT
                order_id,
                COUNT(*) AS item_count,
                COUNT(DISTINCT product_id) AS distinct_product_count,
                COUNT(DISTINCT seller_id) AS distinct_seller_count,
                SUM(price) AS total_item_value,
                SUM(freight_value) AS total_freight_value
            FROM stg_items
            GROUP BY order_id
        ),
        payments_agg AS (
            SELECT
                order_id,
                SUM(payment_value) AS total_payment_value,
                MAX(payment_installments) AS payment_installments_max,
                SUM(CASE WHEN payment_type = 'voucher' THEN payment_value ELSE 0 END) AS voucher_payment_value
            FROM stg_payments
            GROUP BY order_id
        ),
        reviews_agg AS (
            SELECT
                order_id,
                AVG(review_score) AS review_score,
                MAX(review_comment_message) AS review_comment_message
            FROM stg_reviews
            GROUP BY order_id
        )
        SELECT
            o.order_id,
            o.customer_id,
            CAST(STRFTIME(CAST(o.order_purchase_timestamp AS DATE), '%Y%m%d') AS INTEGER) AS purchase_date_key,
            o.order_status,
            o.order_purchase_timestamp,
            o.order_approved_at,
            o.order_delivered_carrier_date,
            o.order_delivered_customer_date,
            o.order_estimated_delivery_date,
            COALESCE(ia.item_count, 0) AS item_count,
            COALESCE(ia.distinct_product_count, 0) AS distinct_product_count,
            COALESCE(ia.distinct_seller_count, 0) AS distinct_seller_count,
            COALESCE(ia.total_item_value, 0.0) AS total_item_value,
            COALESCE(ia.total_freight_value, 0.0) AS total_freight_value,
            COALESCE(pa.total_payment_value, 0.0) AS total_payment_value,
            COALESCE(pa.payment_installments_max, 0) AS payment_installments_max,
            COALESCE(pa.voucher_payment_value, 0.0) AS voucher_payment_value,
            ra.review_score,
            CASE WHEN ra.review_score <= 2 THEN 1 ELSE 0 END AS is_low_review,
            DATE_DIFF('day', o.order_purchase_timestamp, o.order_estimated_delivery_date) AS delivery_days_estimated,
            DATE_DIFF('day', o.order_purchase_timestamp, o.order_delivered_customer_date) AS delivery_days_actual,
            DATE_DIFF('day', o.order_estimated_delivery_date, o.order_delivered_customer_date) AS delay_days,
            CASE
                WHEN o.order_status IN ('canceled', 'unavailable') THEN 'Canceled'
                WHEN o.order_delivered_customer_date IS NULL THEN 'In Transit / Pending'
                WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date THEN 'Late'
                WHEN CAST(o.order_delivered_customer_date AS DATE) = CAST(o.order_estimated_delivery_date AS DATE) THEN 'On Time'
                ELSE 'Early'
            END AS delivery_performance_flag
        FROM stg_orders o
        LEFT JOIN items_agg ia ON o.order_id = ia.order_id
        LEFT JOIN payments_agg pa ON o.order_id = pa.order_id
        LEFT JOIN reviews_agg ra ON o.order_id = ra.order_id;
    """)

    print("\n4. Star-schema table counts & CSV export (for Power BI):")
    tables = [
        "dim_customers",
        "dim_sellers",
        "dim_products",
        "dim_date",
        "fact_order_items",
        "fact_orders",
    ]
    for tbl in tables:
        cnt = con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        out_csv = (PROCESSED_DIR / f"{tbl}.csv").as_posix()
        con.execute(f"COPY {tbl} TO '{out_csv}' (HEADER, DELIMITER ',');")
        print(f"  {tbl:<18}: {cnt:>10,} rows -> {out_csv}")

    con.close()
    print(f"\nDone! DuckDB warehouse saved at: {DB_PATH}")


if __name__ == "__main__":
    verify_raw_files()
    build_star_schema()
