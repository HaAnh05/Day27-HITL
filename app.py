"""Streamlit Human-in-the-Loop (HITL) Operations Dashboard.
Author: Pham Ha Anh (MSSV: 2A202601240)
"""

import pandas as pd
import streamlit as st

from graph import (
    CONFIDENCE_THRESHOLD,
    MOCK_CUSTOMERS,
    build_initial_state,
    graph,
)
from models import read_audit_log

# Page configuration
st.set_page_config(
    page_title="HITL Banking Ops — Pham Ha Anh",
    page_icon="🛡️",
    layout="wide",
)

# Custom header
st.title("🛡️ Human-in-the-Loop (HITL) Banking Ops Console")
st.caption("Operator Portal for AI Agent Retention Proposals & Human Governance | Pham Ha Anh — 2A202601240")

# Initialize graph and active state in session
if "graph" not in st.session_state:
    st.session_state.graph = graph
if "active_customer" not in st.session_state:
    st.session_state.active_customer = None

app_graph = st.session_state.graph

# Sidebar controls
with st.sidebar:
    st.header("⚙️ Evaluation Controls")
    customer_keys = list(MOCK_CUSTOMERS.keys()) + ["Custom..."]
    selected_customer_option = st.selectbox(
        "Select Customer Account",
        customer_keys,
        help="Choose a pre-configured scenario or enter a custom ID.",
    )
    
    if selected_customer_option == "Custom...":
        customer_id_input = st.text_input("Custom Customer ID", value="CUST999")
    else:
        customer_id_input = selected_customer_option

    reviewer_id_input = st.text_input("Operator / Reviewer ID", value="operator_01")

    st.markdown("---")
    if st.button("🚀 Evaluate Customer", type="primary", use_container_width=True):
        thread_config = {"configurable": {"thread_id": customer_id_input}}
        initial_state = build_initial_state(customer_id_input)
        app_graph.invoke(initial_state, thread_config)
        st.session_state.active_customer = customer_id_input
        st.rerun()

    st.markdown("---")
    st.info(
        f"**Policy Guardrails:**\n"
        f"- Confidence Threshold: `{CONFIDENCE_THRESHOLD}`\n"
        f"- `increase_credit_limit`: **Mandatory Human Review**"
    )

# Main Dashboard
st.divider()

if st.session_state.active_customer:
    active_cid = st.session_state.active_customer
    thread_config = {"configurable": {"thread_id": active_cid}}
    state_snapshot = app_graph.get_state(thread_config)
    current_state = state_snapshot.values
    is_pending_review = bool(state_snapshot.next)

    # Customer Profile Cards
    st.subheader(f"📋 Customer Evaluation Card: `{active_cid}`")
    
    m1, m2, m3 = st.columns(3)
    m1.metric("Total Operating Income (TOI)", f"{current_state.get('toi', 0):,.0f} VND")
    churn_rate = current_state.get('churn_probability', 0.0)
    m2.metric("Churn Probability", f"{churn_rate:.2%}")
    conf = current_state.get('confidence_score', 0.0)
    m3.metric("Agent Confidence Score", f"{conf:.2f}", delta=f"{'High' if conf >= CONFIDENCE_THRESHOLD else 'Low'}")

    st.markdown("### 🤖 Agent Proposal & Rationale")
    
    col_action, col_conf = st.columns(2)
    with col_action:
        st.markdown(f"**Proposed Action:** `{current_state.get('proposed_action')}`")
    with col_conf:
        st.markdown(f"**Target System:** `Core Banking API`")
    
    st.info(f"**AI Reasoning:** {current_state.get('reasoning')}")

    # Human-in-the-Loop Interaction Section
    if is_pending_review:
        st.warning(
            "⚠️ **ACTION INTERRUPTED BY POLICY**: This action requires explicit Human Operator verification before execution."
        )

        edit_text = st.text_input(
            "✏️ **Modify Action Payload** (used when clicking 'Edit & Execute'):",
            value=current_state.get("proposed_action", ""),
            key=f"edit_input_{active_cid}",
        )

        b1, b2, b3 = st.columns(3)

        def dispatch_decision(decision: str, modified_payload: str | None = None):
            app_graph.update_state(
                thread_config,
                {
                    "human_decision": decision,
                    "reviewer_id": reviewer_id_input,
                    "edited_action": modified_payload,
                },
            )
            app_graph.invoke(None, thread_config)
            st.rerun()

        with b1:
            if st.button("✅ Approve Action", type="primary", use_container_width=True):
                dispatch_decision("approve")
        with b2:
            if st.button("❌ Reject Action", use_container_width=True):
                dispatch_decision("reject")
        with b3:
            if st.button("📝 Edit & Execute", use_container_width=True):
                dispatch_decision("edit", modified_payload=edit_text)
    else:
        final_exec_status = current_state.get("final_status")
        if final_exec_status:
            if "Aborted" in final_exec_status:
                st.error(f"🛑 **Workflow Result:** {final_exec_status}")
            else:
                st.success(f"🎉 **Workflow Result:** {final_exec_status}")

# Audit Trail Section
st.divider()
st.subheader("📜 System Audit Trail (Immutable & Append-Only)")
audit_records = read_audit_log()

if audit_records:
    df_audit = pd.DataFrame(audit_records)
    st.dataframe(df_audit, use_container_width=True, hide_index=True)
else:
    st.caption("No audit log records found. Run an evaluation to record actions.")
