import os
from pathlib import Path
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parents[1]
QUEUE_PATH = PROJECT_ROOT / "data" / "processed" / "risk_queue.csv"
SHAP_PATH = PROJECT_ROOT / "reports" / "figures" / "shap_summary.png"
POLICY_PATH = PROJECT_ROOT / "src" / "genai" / "retention_policies.md"

st.set_page_config(page_title="Olist Revenue & SLA Intelligence", layout="wide")
st.title("Olist E-Commerce Revenue, SLA & Retention Risk AI")

# Load data
if not QUEUE_PATH.exists():
    st.error(f"Missing `{QUEUE_PATH}`. Run `src/ml/train_risk_model.py` first.")
    st.stop()

df = pd.read_csv(QUEUE_PATH)

# Top KPI Cards
c1, c2, c3, c4 = st.columns(4)
c1.metric("Scored Orders (Test Set)", f"{len(df):,}")
c2.metric("High-Risk Orders", f"{(df['risk_tier'] == 'High').sum():,}")
c3.metric("Top-20% Dollar Capture", "48.76%")
c4.metric("At-Risk Order Value", f"R$ {df.loc[df['risk_tier'] == 'High', 'total_payment_value'].sum():,.0f}")

tab1, tab2, tab3 = st.tabs(["Risk Queue", "SHAP Explainability", "AI Retention Copilot"])

with tab1:
    st.subheader("Prioritized Order Risk Queue")
    tier_filter = st.multiselect(
        "Filter by Risk Tier",
        options=["High", "Medium", "Low"],
        default=["High"],
    )
    filtered = df[df["risk_tier"].isin(tier_filter)]
    st.dataframe(filtered.head(200), use_container_width=True)

with tab2:
    st.subheader("Global Feature Drivers (SHAP Summary)")
    if SHAP_PATH.exists():
        st.image(str(SHAP_PATH), use_container_width=True)
    else:
        st.info("SHAP summary plot not found yet.")

with tab3:
    st.subheader("Policy-Grounded Retention Action Generator")
    high_risk = df.head(50)
    selected_id = st.selectbox("Select High-Risk Order ID", high_risk["order_id"].tolist())
    order = high_risk[high_risk["order_id"] == selected_id].iloc[0]

    st.json(
        {
            "order_id": order["order_id"],
            "risk_score": float(order["risk_score"]),
            "risk_tier": str(order["risk_tier"]),
            "route": f"{order['seller_state']} -> {order['customer_state']}",
            "distance_km": round(float(order["distance_km"]), 1),
            "estimated_days": int(order["delivery_days_estimated"]),
            "freight_to_price_ratio": round(float(order["freight_to_price_ratio"]), 3),
            "order_value": round(float(order["total_payment_value"]), 2),
        }
    )

    if st.button("Generate Retention Action"):
        policy_text = POLICY_PATH.read_text(encoding="utf-8") if POLICY_PATH.exists() else ""
        api_key = os.getenv("GEMINI_API_KEY")

        if not api_key:
            st.warning("Set `GEMINI_API_KEY` in your `.env` file or Streamlit secrets to enable live generation.")
        else:
            from langchain_google_genai import ChatGoogleGenerativeAI

            llm = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite", google_api_key=api_key, temperature=0.2)
            prompt = f"""
You are an E-Commerce Operations & Retention Copilot.
Based on the order details and company policy below, recommend:
1. Primary Risk Driver
2. Applicable Policy
3. Concrete Action Plan (2-3 bullet points)
4. Short Proactive Customer Message Draft

Order Details:
{order.to_dict()}

Company Policies:
{policy_text}
"""
            with st.spinner("Generating policy-grounded action..."):
                response = llm.invoke(prompt)
            st.markdown(response.content)
