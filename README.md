# DAY27_2A202601240_PhamHaAnh

# Lab 27 — Hệ Thống Agent Human-in-the-Loop (HITL) Cho Quản Trị Khách Hàng

**Học viên:** Phạm Hà Anh  
**Mã số sinh viên:** 2A202601240  
**Lớp / Khóa:** AI Engineer Intensive  

---

## 📌 Giới thiệu Tổng quan

Dự án triển khai mô hình **Human-in-the-Loop (HITL)** trong quản trị trải nghiệm và rủi ro rời bỏ khách hàng (Customer Churn Management) cho hệ thống ngân hàng. Hệ thống kết hợp khả năng phân tích tự động của AI Agent với cơ chế giám sát đa tầng của con người nhằm đảm bảo:
1. **An toàn tài chính tuyệt đối:** Mọi hành động tài chính nhạy cảm (`increase_credit_limit`) đều bị chặn và bắt buộc phải qua phê duyệt của chuyên viên vận hành.
2. **Tối ưu hóa vận hành:** Các hành động rủi ro thấp (`send_email`) với độ tin cậy cao ($\ge 0.85$) được tự động hóa hoàn toàn.
3. **Minh bạch và giải trình (Auditability):** Toàn bộ lịch sử duyệt và thực thi được lưu vết dạng append-only, ghi nhận chính xác nội dung hành động thực tế.

---

## 🏗️ Kiến trúc & Luồng Thực thi

```
                    Khách Hàng Đầu Vào (customer_id)
                               │
                               ▼
                    ┌─────────────────────────┐
                    │    evaluate_customer    │  Node Agent suy luận & phân tích
                    │  → proposed_action      │  (TOI & Churn Probability)
                    │  → confidence_score     │
                    │  → reasoning            │
                    └────────────┬────────────┘
                                 │
                                 ▼
                    ┌─────────────────────────┐
                    │      route_action       │  Bộ định tuyến chính sách 3 tầng
                    └────────────┬────────────┘
        ┌────────────────────────┼────────────────────────┐
        │ Rule 1: increase_credit_limit → High-Risk (Hard Policy Override)
        │ Rule 2: send_email & confidence ≥ 0.85 → Auto-Execute
        │ Rule 3: send_email & confidence < 0.85 → Escalate to Human Review
        ▼                                                 ▼
┌───────────────────────┐                  ┌──────────────────────────────┐
│ execute_low_risk_     │                  │   execute_high_risk_action   │
│ action (Tự động chạy) │                  │   ⛔ interrupt_before         │
└───────────┬───────────┘                  └──────────────┬───────────────┘
            │                                             │
            │                                    Giao Diện Streamlit (Human Review)
            │                                    Approve / Reject / Edit
            │                                             │
            │                                update_state() → invoke(None, config)
            │                                             │
            ▼                                             ▼
                     audit_log.json (Append-Only Audit Trail)
```

---

## 📂 Cấu trúc Thư mục

```
Day27_PhamHaAnh_2A202601240/
├── .gitignore               # Cấu hình bỏ qua môi trường ảo, cache & file test tạm
├── README.md                # Tài liệu kỹ thuật & báo cáo hoàn thiện bài lab
├── REFLECTION.md            # Bài phân tích 3 câu hỏi phản biện chuyên sâu
├── requirements.txt         # Danh mục thư viện: langgraph, langchain, streamlit, pydantic, pandas
├── models.py                # Schema Pydantic AuditEntry & tầng truy xuất audit_log.json an toàn
├── graph.py                 # GraphState, Agent Reasoning Node, 3-Tier Policy Router, StateGraph
├── app.py                   # Dashboard Streamlit hiện đại: Action Cards, Human Controls, Audit Viewer
├── audit_log.json           # File lưu trữ nhật ký kiểm toán bất biến
└── tests/
    └── test_hitl.py         # Bộ kiểm thử tự động toàn diện 57 tiêu chí (100% Pass)
```

---

## 🚀 Hướng dẫn Cài đặt & Vận hành

### 1. Khởi tạo môi trường ảo & Cài đặt thư viện
```bash
# Tạo môi trường ảo
python -m venv .venv

# Kích hoạt môi trường ảo (PowerShell)
.\.venv\Scripts\Activate.ps1

# Cài đặt các thư viện cần thiết
pip install -r requirements.txt
```

### 2. Khởi chạy ứng dụng Streamlit
```bash
streamlit run app.py
```
Mở trình duyệt tại đường dẫn: `http://localhost:8501`.

### 3. Quy trình tương tác trên giao diện:
1. **Sidebar:** Lựa chọn hồ sơ khách hàng mẫu (`CUST001`, `CUST002`, `CUST003`) hoặc nhập ID tuỳ ý qua mục `Custom...`. Nhập `Reviewer ID` và nhấn **Evaluate Customer**.
2. **Action Card:** Hệ thống hiển thị các chỉ số tài chính, đề xuất hành động, điểm tin cậy và lý do phân tích từ Agent.
3. **Phê duyệt Human-in-the-Loop:**
   - **Approve Action:** Đồng ý cho phép thực thi đề xuất gốc của Agent.
   - **Reject Action:** Từ chối và huỷ bỏ đề xuất, không thực hiện hành động.
   - **Edit & Execute:** Nhập nội dung chỉnh sửa (ví dụ thay đổi hạn mức cấp tín dụng) vào ô văn bản và nhấn nút để thực thi nội dung mới.
4. **Audit Trail Viewer:** Xem bảng tổng hợp toàn bộ lịch sử các quyết định được hệ thống tự động ghi nhận theo thời gian thực.

---

## ⚖️ Cơ chế Định tuyến 3 Tầng (Routing Policy)

| Quy tắc | Điều kiện kích hoạt | Điểm đến | Ý nghĩa nghiệp vụ |
|---|---|---|---|
| **Rule 1 (Hard Override)** | `proposed_action == "increase_credit_limit"` | $\rightarrow$ `execute_high_risk_action` (Chờ duyệt) | Áp dụng bắt buộc kể cả khi Agent có điểm tin cậy tuyệt đối ($0.99$). Tuyệt đối không cho phép AI bypass quy định an toàn tài chính. |
| **Rule 2 (Auto-Execute)** | `proposed_action == "send_email"` **và** `confidence_score ≥ 0.85` | $\rightarrow$ `execute_low_risk_action` (Tự động) | Giảm tải khối lượng công việc cho con người đối với các tác vụ an toàn có độ chắc chắn cao. |
| **Rule 3 (Escalation)** | `proposed_action == "send_email"` nhưng `confidence_score < 0.85` | $\rightarrow$ `execute_high_risk_action` (Chờ duyệt) | Chuyển quyền quyết định cho con người khi Agent có mức độ hoài nghi về hành vi của khách hàng. |

---

## 🧪 Kiểm thử Tự động (Automated Verification)

Chạy bộ test suite độc lập kiểm thử toàn diện 57 tiêu chí kỹ thuật:

```bash
python tests/test_hitl.py
```

### Kết quả kiểm thử:
```
SECTION    STATUS   TEST DESCRIPTION
===============================================================================================
1.1        PASS     GraphState has all required fields
1.2        PASS     State exists through the graph (customer_id preserved)
1.2        PASS     State not lost while interrupted (customer_id/proposed_action/confidence/reasoning all present)
1.2        PASS     Graph is actually pending (interrupted) before human_decision is set
1.2        PASS     human_decision updatable via update_state (Streamlit path)
1.2        PASS     State after resume still has full customer data
2          PASS     Agent output has proposed_action
2          PASS     Agent output has confidence_score
2          PASS     Agent output has reasoning
2          PASS     0.0 <= confidence_score <= 1.0
3          PASS     route_action(increase_credit_limit, 0.99) -> execute_high_risk_action (Human Review)
3          PASS     NOT routed to auto-execute despite confidence=0.99
3          PASS     End-to-end: increase_credit_limit @ conf=0.99 lands in Human Review (pending)
3          PASS     Policy order: hard rule checked before confidence threshold (0.99 >= 0.85 would auto-pass otherwise)
4          PASS     route_action(send_email, 0.90) -> execute_low_risk_action
4          PASS     End-to-end: send_email @ conf=0.90 auto-executes (no pending interrupt)
4          PASS     Auto-executed action produced a final_status
5          PASS     route_action(send_email, 0.82) -> execute_high_risk_action (Human Review)
5          PASS     End-to-end: send_email @ conf=0.82 escalates to Human Review (pending)
6.1        PASS     Graph compiled with a checkpointer
6.1        PASS     Checkpointer is a MemorySaver
6.2        PASS     execute_high_risk_action has NOT run yet (final_status still empty)
6.2        PASS     Graph is in pending state (snapshot.next non-empty)
6.2        PASS     State still has customer_id/proposed_action/confidence_score/reasoning while pending
6.2        PASS     Graph resumes after Human Review and executes the action
6.2        PASS     Audit log grew by exactly 1 entry after the resume
7.1        PASS     UI references proposed_action
7.1        PASS     UI references confidence_score
7.1        PASS     UI references reasoning
7.1        PASS     UI has an "Approve" button
7.1        PASS     UI has a "Reject" button
7.1        PASS     UI has an "Edit" button
8          PASS     human_decision updated + graph resumed after Approve
8          PASS     Action executed on Approve
8          PASS     Audit log entry written for Approve
9          PASS     human_decision updated + graph resumed after Reject
9          PASS     Action aborted on Reject (not executed)
9          PASS     Audit log entry written for Reject
10         PASS     human_decision + edited_action saved via update_state
10         PASS     State not lost across the edit resume
10         PASS     Final action reflects the human's edited value
10         PASS     Edit decision logged to audit trail
10         PASS     Audit log records the EDITED action (not the original proposal), so the executed value stays traceable
11         PASS     Audit entry has all required keys
12         PASS     Append does not drop pre-existing history
13         PASS     graph.checkpointer is a MemorySaver instance
13         PASS     State retrievable via graph.get_state(config) while interrupted
14         PASS     get_state(config) returns a state with all key fields while pending
14         PASS     Pending state can be updated and graph can resume
15         PASS     get_state with same thread_id retrieves the same pending state
15         PASS     update_state + invoke(None) with same thread_id resumes correctly
15         PASS     A different thread_id does NOT see another thread's pending data
17         PASS     E2E Low Risk + High Confidence: auto-executes without human review
18         PASS     E2E Low Risk + Medium(low) Confidence: goes to Human Review, not executed yet
18         PASS     E2E Low Risk + Medium Confidence: Approve executes it afterward
19         PASS     E2E High Risk: hard rule applies, conf=0.99 does not bypass review
19         PASS     E2E High Risk: Reject aborts the action
===============================================================================================
VERIFICATION SUMMARY: 57/57 checks passed (100.0%)
```

---

## 💡 Phân Tích Chuyên Sâu (Reflection Questions)

Vui lòng xem chi tiết tại [REFLECTION.md](REFLECTION.md) để đọc phần giải thích và phân tích cho 3 bài toán lớn:
1. **`interrupt_before` vs `interrupt_after`**: Cơ chế hiển thị draft trước khi gửi thư và nguyên tắc an toàn chặn trước node phát sinh side-effect.
2. **Chiến lược phòng chống Alert Fatigue**: 5 giải pháp kết hợp từ phân tầng ngưỡng (Dynamic Thresholding), giao diện duyệt theo lô (Batch Review UX), lấy mẫu hậu kiểm (Sampling Audit), phân bổ độ ưu tiên đến tối ưu hóa mô hình.
3. **Hiệu chuẩn độ tin cậy của LLM (Confidence Calibration)**: Rủi ro của việc tự tin ảo giác (Confidently Wrong) và 5 kỹ thuật hiệu chuẩn chuẩn mực như Platt Scaling, Isotonic Regression, Verifier Node và Hard Rule Guardrails.
