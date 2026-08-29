"""LangGraph Human-in-the-Loop (HITL) Workflow for Banking Churn Management.
Author: Pham Ha Anh (MSSV: 2A202601240)

Workflow Architecture:
    [Customer Input] -> [evaluate_customer] -> [route_action]
        |-- Rule 1: High-risk action ("increase_credit_limit") -> [execute_high_risk_action] (INTERRUPTED)
        |-- Rule 2: Low-risk action & confidence >= 0.85        -> [execute_low_risk_action]  (AUTO)
        |-- Rule 3: Low-risk action & confidence < 0.85         -> [execute_high_risk_action] (ESCALATED)
"""

import hashlib
from datetime import datetime, timezone
from typing import Dict, Optional, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from models import AuditEntry, append_audit_entry

# System Constants
DEFAULT_AGENT_ID = "churn-risk-agent"
CONFIDENCE_THRESHOLD = 0.85
HIGH_RISK_ACTION_TYPE = "increase_credit_limit"
LOW_RISK_ACTION_TYPE = "send_email"

# Benchmark Customer Portfolio for testing & demonstration
MOCK_CUSTOMERS: Dict[str, Dict[str, float]] = {
    "CUST001": {"toi": 15_000_000.0, "churn_probability": 0.85},  # High churn -> High-risk action (Rule 1)
    "CUST002": {"toi": 8_000_000.0, "churn_probability": 0.12},   # Low churn, high confidence -> Auto-execute (Rule 2)
    "CUST003": {"toi": 6_500_000.0, "churn_probability": 0.45},   # Moderate churn, sub-threshold confidence -> Escalate (Rule 3)
}


class GraphState(TypedDict):
    """Complete workflow state persisted across graph execution and human interrupts."""
    customer_id: str
    toi: float
    churn_probability: float
    agent_id: str
    proposed_action: str
    confidence_score: float
    reasoning: str
    human_decision: Optional[str]
    edited_action: Optional[str]
    reviewer_id: Optional[str]
    final_status: Optional[str]


def resolve_customer_profile(customer_id: str) -> Dict[str, float]:
    """Retrieve existing customer profile or generate reproducible deterministic mock data."""
    if customer_id in MOCK_CUSTOMERS:
        return MOCK_CUSTOMERS[customer_id]
    
    # Hash-based deterministic fallback for arbitrary customer IDs
    hash_digest = hashlib.sha256(customer_id.encode("utf-8")).hexdigest()
    churn_rate = (int(hash_digest[:8], 16) % 100) / 100.0
    operating_income = 3_000_000.0 + (int(hash_digest[8:16], 16) % 20) * 1_000_000.0
    return {"toi": operating_income, "churn_probability": churn_rate}


def build_initial_state(customer_id: str) -> GraphState:
    """Initialize a clean GraphState for a specific customer before reasoning."""
    profile = resolve_customer_profile(customer_id)
    return GraphState(
        customer_id=customer_id,
        toi=profile["toi"],
        churn_probability=profile["churn_probability"],
        agent_id=DEFAULT_AGENT_ID,
        proposed_action="",
        confidence_score=0.0,
        reasoning="",
        human_decision=None,
        edited_action=None,
        reviewer_id=None,
        final_status=None,
    )


def evaluate_customer(state: GraphState) -> Dict[str, any]:
    """Agent Reasoning Node: Analyzes financial TOI and churn probability to propose retention actions."""
    churn = state["churn_probability"]
    toi = state["toi"]

    if churn >= 0.60:
        action = HIGH_RISK_ACTION_TYPE
        # Confidence scaled proportionally with high churn severity [0.85 -> 0.99]
        confidence = round(min(0.99, 0.85 + (churn - 0.60) * 0.35), 2)
        rationale = (
            f"Customer exhibits elevated churn risk ({churn:.2f}) with significant Total Operating Income "
            f"({toi:,.0f} VND). A credit limit increase is recommended to incentivize retention."
        )
    else:
        action = LOW_RISK_ACTION_TYPE
        # Confidence inversely scaled with uncertainty [0.50 -> 0.98]
        confidence = round(max(0.50, min(0.98, 0.95 - churn * 0.40)), 2)
        rationale = (
            f"Customer exhibits moderate/low churn risk ({churn:.2f}) with TOI of {toi:,.0f} VND. "
            f"A proactive retention email is appropriate without financial exposure."
        )

    return {
        "proposed_action": action,
        "confidence_score": confidence,
        "reasoning": rationale,
    }


def route_action(state: GraphState) -> str:
    """Deterministic 3-Tier Policy Router:
    1. Hard Rule Policy Override: Credit limit increases always trigger Human Review.
    2. Auto-Execution: Safe actions with confidence >= threshold proceed automatically.
    3. Escalation: Safe actions with low confidence (< threshold) escalate to Human Review.
    """
    proposed_action = state.get("proposed_action", "")
    confidence = state.get("confidence_score", 0.0)

    # Tier 1: Strict policy override takes precedence over any AI confidence score
    if proposed_action == HIGH_RISK_ACTION_TYPE:
        return "execute_high_risk_action"

    # Tier 2: Auto-execution for high-confidence safe actions
    if confidence >= CONFIDENCE_THRESHOLD:
        return "execute_low_risk_action"

    # Tier 3: Escalation for uncertain proposals
    return "execute_high_risk_action"


def record_audit_log(state: GraphState, reviewer: str, decision: str, executed_action: str) -> None:
    """Create and persist an immutable AuditEntry recording the decision outcome."""
    audit_entry = AuditEntry(
        timestamp=datetime.now(timezone.utc).isoformat(),
        agent_id=state.get("agent_id", DEFAULT_AGENT_ID),
        action=executed_action,
        confidence=state.get("confidence_score", 0.0),
        reviewer_id=reviewer,
        decision=decision,
    )
    append_audit_entry(audit_entry)


def execute_low_risk_action(state: GraphState) -> Dict[str, str]:
    """Automated execution node for pre-approved low-risk actions (Rule 2)."""
    action = state["proposed_action"]
    record_audit_log(
        state=state,
        reviewer="system_auto",
        decision="auto_approved",
        executed_action=action,
    )
    return {"final_status": f"Auto-executed: {action}"}


def execute_high_risk_action(state: GraphState) -> Dict[str, str]:
    """Human-gated execution node. Runs only after human review resumes the graph."""
    decision = state.get("human_decision")
    reviewer = state.get("reviewer_id") or "unspecified_reviewer"
    target_action = state["proposed_action"]

    if decision == "approve":
        status = f"Executed (approved): {target_action}"
    elif decision == "edit":
        # Log the actual human-modified payload for true audit traceability
        target_action = state.get("edited_action") or target_action
        status = f"Executed (edited): {target_action}"
    elif decision == "reject":
        status = f"Aborted (rejected): {target_action}"
    else:
        status = "Aborted: no human decision recorded"
        decision = "pending"

    record_audit_log(
        state=state,
        reviewer=reviewer,
        decision=decision,
        executed_action=target_action,
    )
    return {"final_status": status}


def build_graph():
    """Construct and compile the HITL StateGraph with interrupt barriers and memory saver."""
    builder = StateGraph(GraphState)

    # Register workflow nodes
    builder.add_node("evaluate_customer", evaluate_customer)
    builder.add_node("execute_low_risk_action", execute_low_risk_action)
    builder.add_node("execute_high_risk_action", execute_high_risk_action)

    # Define edges & routing
    builder.add_edge(START, "evaluate_customer")
    builder.add_conditional_edges(
        "evaluate_customer",
        route_action,
        {
            "execute_low_risk_action": "execute_low_risk_action",
            "execute_high_risk_action": "execute_high_risk_action",
        },
    )
    builder.add_edge("execute_low_risk_action", END)
    builder.add_edge("execute_high_risk_action", END)

    # Persistent in-memory checkpointer & interrupt gateway before high-risk execution
    checkpoint_saver = MemorySaver()
    return builder.compile(
        checkpointer=checkpoint_saver,
        interrupt_before=["execute_high_risk_action"]
    )


# Export compiled graph instance
graph = build_graph()
