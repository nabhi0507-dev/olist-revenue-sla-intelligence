from pathlib import Path
import duckdb
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import shap
from xgboost import XGBClassifier
from sklearn.metrics import roc_auc_score, average_precision_score
from sklearn.model_selection import train_test_split

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
FIGURES_DIR = PROJECT_ROOT / "reports" / "figures"
DB_PATH = PROCESSED_DIR / "olist_warehouse.duckdb"


def haversine_km(lat1, lon1, lat2, lon2):
    """Vectorized Haversine distance in kilometers."""
    r = 6371.0
    lat1, lon1, lat2, lon2 = map(np.radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = np.sin(dlat / 2.0) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2.0) ** 2
    return 2 * r * np.arcsin(np.sqrt(a))


def load_features() -> pd.DataFrame:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    query = """
        SELECT
            fo.order_id,
            fo.order_purchase_timestamp,
            fo.total_item_value,
            fo.total_freight_value,
            fo.total_payment_value,
            fo.payment_installments_max,
            fo.voucher_payment_value,
            fo.item_count,
            fo.distinct_product_count,
            fo.distinct_seller_count,
            fo.delivery_days_estimated,
            fo.is_low_review,
            c.customer_state,
            c.avg_lat AS cust_lat,
            c.avg_lng AS cust_lng,
            s.seller_state,
            s.avg_lat AS seller_lat,
            s.avg_lng AS seller_lng,
            p.product_weight_g,
            p.product_volume_cm3,
            p.product_photos_qty,
            p.product_description_length
        FROM fact_orders fo
        INNER JOIN dim_customers c ON fo.customer_id = c.customer_id
        INNER JOIN (
            SELECT
                order_id,
                ANY_VALUE(seller_id) AS seller_id,
                ANY_VALUE(product_id) AS product_id
            FROM fact_order_items
            GROUP BY order_id
        ) oi ON fo.order_id = oi.order_id
        LEFT JOIN dim_sellers s ON oi.seller_id = s.seller_id
        LEFT JOIN dim_products p ON oi.product_id = p.product_id
        WHERE fo.order_status = 'delivered'
          AND fo.review_score IS NOT NULL;
    """
    df = con.execute(query).df()
    con.close()

    # Feature engineering (at-checkout, zero leakage)
    df["freight_to_price_ratio"] = np.where(
        df["total_item_value"] > 0,
        df["total_freight_value"] / df["total_item_value"],
        0.0,
    )
    df["voucher_share"] = np.where(
        df["total_payment_value"] > 0,
        df["voucher_payment_value"] / df["total_payment_value"],
        0.0,
    )
    df["is_interstate"] = (df["seller_state"] != df["customer_state"]).astype(int)
    df["is_multi_seller"] = (df["distinct_seller_count"] > 1).astype(int)
    df["distance_km"] = haversine_km(
        df["seller_lat"], df["seller_lng"], df["cust_lat"], df["cust_lng"]
    )
    df["product_info_score"] = (
        df["product_photos_qty"].fillna(0) * 0.5
        + np.log1p(df["product_description_length"].fillna(0))
    )
    return df


def main():
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    df = load_features()
    feature_cols = [
        "total_item_value",
        "total_freight_value",
        "freight_to_price_ratio",
        "payment_installments_max",
        "voucher_share",
        "item_count",
        "distinct_product_count",
        "is_multi_seller",
        "delivery_days_estimated",
        "is_interstate",
        "distance_km",
        "product_weight_g",
        "product_volume_cm3",
        "product_info_score",
    ]

    X = df[feature_cols].fillna(df[feature_cols].median())
    y = df["is_low_review"].astype(int)

    X_train, X_test, y_train, y_test, idx_train, idx_test = train_test_split(
        X, y, df.index, test_size=0.2, random_state=42, stratify=y
    )

    scale_pos_weight = (y_train == 0).sum() / max((y_train == 1).sum(), 1)
    model = XGBClassifier(
        n_estimators=300,
        max_depth=5,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        scale_pos_weight=scale_pos_weight,
        eval_metric="logloss",
        random_state=42,
    )
    model.fit(X_train, y_train)

    y_prob = model.predict_proba(X_test)[:, 1]
    roc_auc = roc_auc_score(y_test, y_prob)
    pr_auc = average_precision_score(y_test, y_prob)

    # Business metric: Top-20% dollar capture of low-review order value
    eval_df = df.loc[idx_test, ["order_id", "total_payment_value", "is_low_review"]].copy()
    eval_df["risk_score"] = y_prob
    eval_df = eval_df.sort_values("risk_score", ascending=False)

    top_n = int(len(eval_df) * 0.20)
    total_bad_value = eval_df.loc[eval_df["is_low_review"] == 1, "total_payment_value"].sum()
    captured_bad_value = eval_df.head(top_n).loc[
        eval_df.head(top_n)["is_low_review"] == 1, "total_payment_value"
    ].sum()
    capture_pct = (captured_bad_value / total_bad_value * 100) if total_bad_value > 0 else 0.0

    print(f"ROC-AUC                : {roc_auc:.4f}")
    print(f"PR-AUC                 : {pr_auc:.4f}")
    print(f"Top-20% Dollar Capture : {capture_pct:.2f}%")

    # Save prioritized risk queue for Streamlit / GenAI copilot
    queue = df.loc[idx_test, ["order_id", "customer_state", "seller_state", "total_payment_value", "delivery_days_estimated", "distance_km", "freight_to_price_ratio", "is_low_review"]].copy()
    queue["risk_score"] = np.round(y_prob, 4)
    queue["risk_tier"] = pd.cut(
        queue["risk_score"],
        bins=[-0.01, 0.40, 0.65, 1.0],
        labels=["Low", "Medium", "High"],
    )
    queue = queue.sort_values("risk_score", ascending=False)
    queue_path = PROCESSED_DIR / "risk_queue.csv"
    queue.to_csv(queue_path, index=False)
    print(f"Saved risk queue       : {queue_path} ({len(queue):,} rows)")

    # SHAP summary plot
    explainer = shap.TreeExplainer(model)
    sample = X_test.sample(min(2000, len(X_test)), random_state=42)
    shap_values = explainer.shap_values(sample)

    plt.figure(figsize=(10, 6))
    shap.summary_plot(shap_values, sample, show=False)
    plt.tight_layout()
    shap_path = FIGURES_DIR / "shap_summary.png"
    plt.savefig(shap_path, dpi=150)
    plt.close()
    print(f"Saved SHAP plot        : {shap_path}")


if __name__ == "__main__":
    main()
