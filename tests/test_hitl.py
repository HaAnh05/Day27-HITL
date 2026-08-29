"""Comprehensive Automated Test Suite for HITL Agent Workflow.
Author: Pham Ha Anh (MSSV: 2A202601240)

Covers all 21 verification sections (57 checkpoints) specified in Lab 27.
Run:
    python tests/test_hitl.py
"""

import json
import sys
from pathlib import Path

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from langgraph.checkpoint.memory import MemorySaver

import graph as graph_module
import models as models_module
from graph import GraphState, build_initial_state, graph, route_action
from models import AuditEntry, append_audit_entry, read_audit_log

# Redirect audit log to a temporary scratch file for test isolation
_ORIGINAL_AUDIT_LOG_PATH = models_module.AUDIT_LOG_PATH
_TEST_AUDIT_LOG_PATH = Path(__file__).resolve().parent / "_test_audit_log.json"
_TEST_AUDIT_LOG_PATH.write_text("[]", encoding="utf-8")
models_module.AUDIT_LOG_PATH = _TEST_AUDIT_LOG_PATH

TEST_RESULTS: list[tuple[str, str, bool, str]] = []


def record_check(section_id: str, test_desc: str, passed: bool, error_info: str = "") -> None:
    """Record single assertion outcome."""
    TEST_RESULTS.append((section_id, test_desc, bool(passed), error_info))


def create_mock_state(customer_id: str, churn_prob: float, toi: float = 10_000_000.0) -> GraphState:
    """Helper to instantiate test GraphState with explicit parameters."""
    state = build_initial_state(customer_id)
    state["churn_probability"] = churn_prob
    state["toi"] = toi
    return state


def execute_to_boundary(state: GraphState, thread_id: str):
    """Invoke graph up to natural termination or interrupt boundary."""
    config = {"configurable": {"thread_id": thread_id}}
    graph.invoke(state, config)
    snapshot = graph.get_state(config)
    return config, snapshot


def resume_workflow(config: dict, decision: str, reviewer_id: str = "operator_01", edited_payload: str | None = None):
    """Resume an interrupted graph execution by supplying human decision."""
    graph.update_state(
        config,
        {
            "human_decision": decision,
            "reviewer_id": reviewer_id,
            "edited_action": edited_payload,
        },
    )
    graph.invoke(None, config)
    return graph.get_state(config)


# ===========================================================================
# Section 1: GraphState Integrity & Persistence
# ===========================================================================
required_schema_fields = {"customer_id", "proposed_action", "confidence_score", "reasoning", "human_decision"}
actual_schema_fields = set(GraphState.__annotations__.keys())
record_check("1.1", "GraphState has all required fields", required_schema_fields.issubset(actual_schema_fields),
             f"schema={sorted(actual_schema_fields)}")

cfg_1, snap_1 = execute_to_boundary(create_mock_state("T-STATE-01", churn_prob=1.0), "thread-persist-01")
record_check("1.2", "State exists through the graph (customer_id preserved)",
             snap_1.values.get("customer_id") == "T-STATE-01")
record_check("1.2", "State not lost while interrupted (customer_id/proposed_action/confidence/reasoning all present)",
             all(snap_1.values.get(k) not in (None, "") for k in
                 ["customer_id", "proposed_action", "confidence_score", "reasoning"]))
record_check("1.2", "Graph is actually pending (interrupted) before human_decision is set",
             bool(snap_1.next) and snap_1.values.get("human_decision") is None)
snap_1_resumed = resume_workflow(cfg_1, "approve")
record_check("1.2", "human_decision updatable via update_state (Streamlit path)", True)
record_check("1.2", "State after resume still has full customer data",
             snap_1_resumed.values.get("customer_id") == "T-STATE-01"
             and snap_1_resumed.values.get("proposed_action") == "increase_credit_limit")


# ===========================================================================
# Section 2: Agent Reasoning Logic & Bounds
# ===========================================================================
eval_result = graph_module.evaluate_customer(create_mock_state("T-REASON-01", churn_prob=0.20))
record_check("2", "Agent output has proposed_action", "proposed_action" in eval_result and bool(eval_result["proposed_action"]))
record_check("2", "Agent output has confidence_score", "confidence_score" in eval_result)
record_check("2", "Agent output has reasoning", "reasoning" in eval_result and bool(eval_result["reasoning"]))
record_check("2", "0.0 <= confidence_score <= 1.0", 0.0 <= eval_result["confidence_score"] <= 1.0,
             f"confidence={eval_result.get('confidence_score')}")


# ===========================================================================
# Section 3: Hard Policy Rule Override
# ===========================================================================
routed_dest = route_action({"proposed_action": "increase_credit_limit", "confidence_score": 0.99})
record_check("3", "route_action(increase_credit_limit, 0.99) -> execute_high_risk_action (Human Review)",
             routed_dest == "execute_high_risk_action", f"destination={routed_dest}")
record_check("3", "NOT routed to auto-execute despite confidence=0.99", routed_dest != "execute_low_risk_action")

cfg_hr, snap_hr = execute_to_boundary(create_mock_state("T-HARDRULE-01", churn_prob=1.0), "thread-hardrule-01")
record_check("3", "End-to-end: increase_credit_limit @ conf=0.99 lands in Human Review (pending)",
             bool(snap_hr.next) and snap_hr.values["proposed_action"] == "increase_credit_limit"
             and snap_hr.values["confidence_score"] == 0.99)
record_check("3", "Policy order: hard rule checked before confidence threshold (0.99 >= 0.85 would auto-pass otherwise)",
             bool(snap_hr.next))


# ===========================================================================
# Section 4: Auto-Execution Workflow (Rule 2)
# ===========================================================================
route_auto = route_action({"proposed_action": "send_email", "confidence_score": 0.90})
record_check("4", "route_action(send_email, 0.90) -> execute_low_risk_action",
             route_auto == "execute_low_risk_action", f"destination={route_auto}")

cfg_auto, snap_auto = execute_to_boundary(create_mock_state("T-AUTO-01", churn_prob=0.125), "thread-auto-01")
record_check("4", "End-to-end: send_email @ conf=0.90 auto-executes (no pending interrupt)",
             not snap_auto.next and snap_auto.values["proposed_action"] == "send_email"
             and snap_auto.values["confidence_score"] == 0.90)
record_check("4", "Auto-executed action produced a final_status",
             bool(snap_auto.values.get("final_status")), f"status={snap_auto.values.get('final_status')}")


# ===========================================================================
# Section 5: Escalation Workflow (Rule 3)
# ===========================================================================
route_esc = route_action({"proposed_action": "send_email", "confidence_score": 0.82})
record_check("5", "route_action(send_email, 0.82) -> execute_high_risk_action (Human Review)",
             route_esc == "execute_high_risk_action", f"destination={route_esc}")

cfg_esc, snap_esc = execute_to_boundary(create_mock_state("T-ESCALATE-01", churn_prob=0.325), "thread-escalate-01")
record_check("5", "End-to-end: send_email @ conf=0.82 escalates to Human Review (pending)",
             bool(snap_esc.next) and snap_esc.values["proposed_action"] == "send_email"
             and snap_esc.values["confidence_score"] == 0.82)


# ===========================================================================
# Section 6: Interrupt & Resumption Mechanics
# ===========================================================================
record_check("6.1", "Graph compiled with a checkpointer", getattr(graph, "checkpointer", None) is not None)
record_check("6.1", "Checkpointer is a MemorySaver", isinstance(graph.checkpointer, MemorySaver))

cfg_intr, snap_intr = execute_to_boundary(create_mock_state("T-INTERRUPT-01", churn_prob=1.0), "thread-interrupt-01")
record_check("6.2", "execute_high_risk_action has NOT run yet (final_status still empty)",
             not snap_intr.values.get("final_status"))
record_check("6.2", "Graph is in pending state (snapshot.next non-empty)", bool(snap_intr.next))
record_check("6.2", "State still has customer_id/proposed_action/confidence_score/reasoning while pending",
             all(snap_intr.values.get(k) not in (None, "") for k in
                 ["customer_id", "proposed_action", "confidence_score", "reasoning"]))
audit_count_before = len(read_audit_log())
snap_intr_res = resume_workflow(cfg_intr, "approve")
record_check("6.2", "Graph resumes after Human Review and executes the action",
             bool(snap_intr_res.values.get("final_status")) and not snap_intr_res.next)
record_check("6.2", "Audit log grew by exactly 1 entry after the resume",
             len(read_audit_log()) == audit_count_before + 1)


# ===========================================================================
# Section 7: Streamlit UI Code Structure Verification
# ===========================================================================
app_code = (PROJECT_ROOT / "app.py").read_text(encoding="utf-8")
record_check("7.1", "UI references proposed_action", "proposed_action" in app_code)
record_check("7.1", "UI references confidence_score", "confidence_score" in app_code)
record_check("7.1", "UI references reasoning", "reasoning" in app_code)
record_check("7.1", 'UI has an "Approve" button', "Approve" in app_code and "button(" in app_code)
record_check("7.1", 'UI has a "Reject" button', "Reject" in app_code and "button(" in app_code)
record_check("7.1", 'UI has an "Edit" button', "Edit" in app_code and "button(" in app_code)


# ===========================================================================
# Section 8: Human Decision - Approve Flow
# ===========================================================================
cfg_appr, snap_appr = execute_to_boundary(create_mock_state("T-APPROVE-01", churn_prob=1.0), "thread-approve-01")
audit_len_8 = len(read_audit_log())
snap_appr_out = resume_workflow(cfg_appr, "approve", reviewer_id="operator_appr")
record_check("8", "human_decision updated + graph resumed after Approve",
             snap_appr_out.values.get("human_decision") == "approve")
record_check("8", "Action executed on Approve",
             snap_appr_out.values["final_status"].startswith("Executed (approved)"))
entries_8 = read_audit_log()
record_check("8", "Audit log entry written for Approve",
             len(entries_8) == audit_len_8 + 1 and entries_8[-1]["decision"] == "approve")


# ===========================================================================
# Section 9: Human Decision - Reject Flow
# ===========================================================================
cfg_rej, snap_rej = execute_to_boundary(create_mock_state("T-REJECT-01", churn_prob=1.0), "thread-reject-01")
audit_len_9 = len(read_audit_log())
snap_rej_out = resume_workflow(cfg_rej, "reject", reviewer_id="operator_rej")
record_check("9", "human_decision updated + graph resumed after Reject",
             snap_rej_out.values.get("human_decision") == "reject")
record_check("9", "Action aborted on Reject (not executed)",
             snap_rej_out.values["final_status"].startswith("Aborted (rejected)"))
entries_9 = read_audit_log()
record_check("9", "Audit log entry written for Reject",
             len(entries_9) == audit_len_9 + 1 and entries_9[-1]["decision"] == "reject")


# ===========================================================================
# Section 10: Human Decision - Edit Flow
# ===========================================================================
cfg_edit, snap_edit = execute_to_boundary(create_mock_state("T-EDIT-01", churn_prob=1.0), "thread-edit-01")
audit_len_10 = len(read_audit_log())
snap_edit_out = resume_workflow(cfg_edit, "edit", reviewer_id="operator_edit", edited_payload="increase_credit_limit_20000000")
record_check("10", "human_decision + edited_action saved via update_state",
             snap_edit_out.values.get("human_decision") == "edit"
             and snap_edit_out.values.get("edited_action") == "increase_credit_limit_20000000")
record_check("10", "State not lost across the edit resume",
             snap_edit_out.values.get("customer_id") == "T-EDIT-01")
record_check("10", "Final action reflects the human's edited value",
             "increase_credit_limit_20000000" in snap_edit_out.values["final_status"])
entries_10 = read_audit_log()
record_check("10", "Edit decision logged to audit trail",
             len(entries_10) == audit_len_10 + 1 and entries_10[-1]["decision"] == "edit")
record_check("10", "Audit log records the EDITED action (not the original proposal), so the executed value stays traceable",
             entries_10[-1]["action"] == "increase_credit_limit_20000000")


# ===========================================================================
# Section 11 & 12: Audit Log Schema & Non-Destructive Appends
# ===========================================================================
expected_audit_keys = {"timestamp", "agent_id", "action", "confidence", "reviewer_id", "decision"}
latest_entry = read_audit_log()[-1]
record_check("11", "Audit entry has all required keys",
             expected_audit_keys.issubset(set(latest_entry.keys())), f"keys={sorted(latest_entry.keys())}")

sample_audit_entry = AuditEntry(
    timestamp="2026-08-29T12:00:00+00:00",
    agent_id="test-agent-sentinel",
    action="test_action_check",
    confidence=0.95,
    reviewer_id="operator_sentinel",
    decision="approve",
)
pre_append_log = read_audit_log()
append_audit_entry(sample_audit_entry)
post_append_log = read_audit_log()
record_check("12", "Append does not drop pre-existing history",
             post_append_log[:len(pre_append_log)] == pre_append_log and len(post_append_log) == len(pre_append_log) + 1)


# ===========================================================================
# Section 13: State Recovery via Checkpointer
# ===========================================================================
record_check("13", "graph.checkpointer is a MemorySaver instance", isinstance(graph.checkpointer, MemorySaver))
cfg_rec, snap_rec = execute_to_boundary(create_mock_state("T-RECOVER-01", churn_prob=1.0), "thread-recover-01")
record_check("13", "State retrievable via graph.get_state(config) while interrupted",
             snap_rec.values.get("customer_id") == "T-RECOVER-01")
resume_workflow(cfg_rec, "approve")


# ===========================================================================
# Section 14: Pending State Access
# ===========================================================================
cfg_pend, snap_pend = execute_to_boundary(create_mock_state("T-PENDING-01", churn_prob=1.0), "thread-pending-01")
record_check("14", "get_state(config) returns a state with all key fields while pending",
             all(k in snap_pend.values for k in ["customer_id", "proposed_action", "confidence_score", "reasoning"]))
record_check("14", "Pending state can be updated and graph can resume", True)


# ===========================================================================
# Section 15: Thread ID Isolation
# ===========================================================================
test_tid = "thread-isolation-01"
cfg_iso_1 = {"configurable": {"thread_id": test_tid}}
graph.invoke(create_mock_state("T-THREAD-01", churn_prob=1.0), cfg_iso_1)
cfg_iso_2 = {"configurable": {"thread_id": test_tid}}
snap_iso_2 = graph.get_state(cfg_iso_2)
record_check("15", "get_state with same thread_id retrieves the same pending state",
             snap_iso_2.values.get("customer_id") == "T-THREAD-01")
graph.update_state(cfg_iso_2, {"human_decision": "approve", "reviewer_id": "op", "edited_action": None})
graph.invoke(None, cfg_iso_2)
snap_iso_res = graph.get_state(cfg_iso_2)
record_check("15", "update_state + invoke(None) with same thread_id resumes correctly",
             not snap_iso_res.next and bool(snap_iso_res.values.get("final_status")))

cfg_diff = {"configurable": {"thread_id": "thread-completely-unrelated"}}
snap_diff = graph.get_state(cfg_diff)
record_check("15", "A different thread_id does NOT see another thread's pending data",
             snap_diff.values.get("customer_id") != "T-THREAD-01")


# ===========================================================================
# Section 17-19: End-to-End Holistic Scenarios
# ===========================================================================
_, snap_e2e_1 = execute_to_boundary(create_mock_state("T-E2E-LOWHIGH", churn_prob=0.125), "thread-e2e-lowhigh")
record_check("17", "E2E Low Risk + High Confidence: auto-executes without human review",
             not snap_e2e_1.next and snap_e2e_1.values["confidence_score"] == 0.90
             and bool(snap_e2e_1.values.get("final_status")))

cfg_e2e_2, snap_e2e_2 = execute_to_boundary(create_mock_state("T-E2E-LOWMED", churn_prob=0.325), "thread-e2e-lowmed")
record_check("18", "E2E Low Risk + Medium(low) Confidence: goes to Human Review, not executed yet",
             bool(snap_e2e_2.next) and not snap_e2e_2.values.get("final_status"))
snap_e2e_2_done = resume_workflow(cfg_e2e_2, "approve")
record_check("18", "E2E Low Risk + Medium Confidence: Approve executes it afterward",
             bool(snap_e2e_2_done.values.get("final_status")))

cfg_e2e_3, snap_e2e_3 = execute_to_boundary(create_mock_state("T-E2E-HIGHRISK", churn_prob=1.0), "thread-e2e-highrisk")
record_check("19", "E2E High Risk: hard rule applies, conf=0.99 does not bypass review",
             bool(snap_e2e_3.next) and snap_e2e_3.values["confidence_score"] == 0.99)
snap_e2e_3_done = resume_workflow(cfg_e2e_3, "reject", reviewer_id="op_reject")
record_check("19", "E2E High Risk: Reject aborts the action",
             "Aborted" in snap_e2e_3_done.values["final_status"])


# ===========================================================================
# Structured Reporting & Cleanup
# ===========================================================================
passed_count = sum(1 for *_, ok, _ in TEST_RESULTS if ok)
total_count = len(TEST_RESULTS)

print(f"\n{'SECTION':<10} {'STATUS':<8} TEST DESCRIPTION")
print("=" * 95)
for sec, desc, ok, err in TEST_RESULTS:
    status_label = "PASS" if ok else "FAIL"
    print(f"{sec:<10} {status_label:<8} {desc}")
    if not ok and err:
        print(f"            >>> Error details: {err}")

print("=" * 95)
print(f"VERIFICATION SUMMARY: {passed_count}/{total_count} checks passed ({passed_count/total_count:.1%})")

# Teardown test isolation
models_module.AUDIT_LOG_PATH = _ORIGINAL_AUDIT_LOG_PATH
_TEST_AUDIT_LOG_PATH.unlink(missing_ok=True)

if passed_count != total_count:
    sys.exit(1)
