# Phân Tích & Trả Lời Câu Hỏi Phản Biện — Lab 27 (HITL Agent)

**Học viên:** Phạm Hà Anh  
**Mã số sinh viên:** 2A202601240  
**Chủ đề:** Hệ thống Agent Human-in-the-Loop & Kiến trúc Quản trị Quyết định An toàn  

---

## Câu 1: Lựa chọn giữa `interrupt_before` và `interrupt_after` khi Human Operator cần viết lại (rewrite) Email giữ chân khách hàng

### 1. Phân tích ngữ cảnh kỹ thuật:
Mục tiêu là cho phép con người rà soát và chỉnh sửa nội dung email giữ chân khách hàng (retention email) sau khi agent đã soạn thảo bản nháp (draft), trước khi email đó được đưa vào node định tuyến gửi đi.

### 2. Quyết định & Khuyến nghị:
Ta cần cấu hình: **`interrupt_before` đặt tại node tiếp theo (node gửi/định tuyến)**, tức `interrupt_before=["route_or_send_node"]` (hoặc `interrupt_after=["generate_retention_email"]` nhưng với tư duy thiết kế bảo mật là chặn trước cổng vào của side-effect).

### 3. Lập luận chuyên sâu:

```
[Agent: generate_retention_email]  ---> Tạo email_draft trong GraphState
               │
      ⛔ INTERRUPT_BEFORE ["send_email_node"]
               │
       [Human Reviewer trên UI]    ---> Đọc draft, chỉnh sửa (Rewrite)
               │
        update_state(config, {"email_draft": edited_text})
               │
       [Resume: invoke(None)]
               │
               ▼
[System: send_email_node]          ---> Gửi email đã chỉnh sửa ra ngoài
```

* **Về mặt vòng đời State trong LangGraph:**
  - Để con người có thể "rewrite" (viết lại/chỉnh sửa), trong `GraphState` bắt buộc phải có nội dung bản nháp (`email_draft`). Do đó, node `generate_retention_email` phải được thực thi hoàn tất trước.
  - Nếu đặt `interrupt_before=["generate_retention_email"]`, graph sẽ dừng lại trước khi agent kịp sinh nháp. Operator sẽ không có dữ liệu gì để xem xét ngoài prompt thô, biến quy trình từ "Human-in-the-Loop AI Collaboration" thành việc con người phải tự viết tay thủ công.
* **Nguyên tắc Phòng thủ Cổng vào (Gatekeeping Pattern):**
  - Trong kiến trúc hệ thống phân tán và bảo mật, quy tắc vàng là: **Luôn đặt chốt chặn ngay trước node có khả năng sinh ra tác dụng phụ (side-effect)** — như gửi email thật tới khách hàng, phát sinh giao dịch tài chính hoặc gọi external API.
  - Việc cấu hình `interrupt_before` trên node gửi thư (`send_email_node`) đảm bảo rằng cho dù quá trình sinh nội dung có bị lỗi, hallucinate hoặc sinh sai biến số, bức thư sẽ không bao giờ lọt ra môi trường bên ngoài mà chưa có sự đồng ý của con người.

---

## Câu 2: Giải pháp Kiến trúc & UX chống Hội chứng Mệt mỏi Cảnh báo (Alert Fatigue)

### 1. Phân tích bài toán:
Hệ thống phát sinh **500 hành động `send_email` mỗi ngày** bị kẹt ở mức confidence `0.82` (ngay sát dưới ngưỡng phê duyệt tự động `0.85`). Nếu bắt buộc operator phải mở từng thẻ và click duyệt 500 lần/ngày, operator sẽ rơi vào trạng thái **Alert Fatigue** (quá tải nhận thức), dẫn đến hành vi "nhắm mắt duyệt hàng loạt" (rubber-stamping), làm vô hiệu hoá hoàn toàn mục tiêu an toàn của HITL.

### 2. Các giải pháp toàn diện từ UI/UX đến Kiến trúc:

```
                          Queue 500 Email (Confidence 0.82)
                                          │
       ┌──────────────────────────────────┼──────────────────────────────────┐
       ▼                                  ▼                                  ▼
[Dynamic Thresholding]           [Batch Review UX]                 [Risk-Based Triage]
Hạ ngưỡng riêng cho email        Gom cụm duyệt theo lô             Ưu tiên case TOI cao lên đầu
(Low-risk action: 0.80)          ("Approve All Verified")          (Phân bổ sự tập trung tối ưu)
```

1. **Phân tầng ngưỡng linh hoạt theo mức độ rủi ro (Risk-Differentiated Thresholding):**
   - Không nên áp dụng một ngưỡng cứng `0.85` cho tất cả mọi hành động. `send_email` là tác vụ có thể đảo ngược (low-risk, reversible), trong khi `increase_credit_limit` là tác vụ tài chính rủi ro cao (irreversible).
   - Thiết lập ngưỡng riêng cho email là `0.80`. Các case có confidence `0.82` sẽ được tự động thực thi, giảm ngay 500 cảnh báo mỗi ngày xuống mức tối thiểu.
2. **Thiết kế Giao diện Duyệt theo Lô (Batch / Bulk Review Dashboard):**
   - Thay vì hiển thị từng Action Card đơn lẻ, gom 500 email này vào một bảng danh sách (Table View) với các cột tóm tắt: Tên khách hàng, TOI, Churn Score, Tiêu đề Email.
   - Cung cấp tính năng lọc nhanh và nút **"Approve Selected"** / **"Approve All High-Confidence Drafts"**, cho phép operator xử lý 50 case trong một lần quét mắt.
3. **Chuyển từ Tiền kiểm 100% sang Hậu kiểm theo tỷ lệ (Sampling & Post-hoc Quality Audit):**
   - Áp dụng cơ chế: Cho phép hệ thống tự động gửi các email ở khoảng `0.80 - 0.84` kèm gắn nhãn `[Flagged: Low-Confidence]`.
   - Hệ thống tự động trích xuất ngẫu nhiên **10% (50 case/ngày)** đưa vào hàng đợi kiểm toán định kỳ để đánh giá chất lượng thay vì làm tắc nghẽn toàn bộ quy trình vận hành.
4. **Phân loại mức độ ưu tiên thông minh (Priority Severity Triage):**
   - Sắp xếp hàng đợi theo giá trị vòng đời khách hàng ($TOI \times Churn\_Probability$). Operator sẽ tập trung duyệt kỹ lưỡng cho nhóm 5% khách hàng VIP/doanh thu lớn nhất, còn các trường hợp ít tác động tài chính sẽ áp dụng quy trình tinh gọn.
5. **Hiệu chỉnh mô hình tại gốc (Root-Cause Model Re-calibration):**
   - Hiện tượng 500 case cùng bị kẹt ở `0.82` chỉ ra rằng prompt hoặc mô hình đang có sự thiên lệch (systematic under-confidence). Cần bổ sung few-shot examples rõ ràng vào prompt của reasoning node để mô hình phân định rõ hơn giữa case chắc chắn và case không chắc chắn.

---

## Câu 3: Rủi ro từ Self-Reported Confidence của LLM & Kỹ thuật Calibration

### 1. Bản chất nguy hiểm của điểm số tự báo cáo (Self-Reported Confidence):
- **Ngộ nhận giữa Độ trôi chảy (Fluency) và Độ chính xác (Factuality):** LLM sinh ra văn bản dựa trên xác suất chuỗi từ ngữ (token logits). Khi mô hình tự viết ra `"confidence_score: 0.95"`, con số này chỉ thể hiện **sự tự tin về mặt cấu trúc ngữ pháp và phong cách diễn đạt**, hoàn toàn không phản ánh tính đúng đắn của dữ liệu thực tế bên trong.
- **Hiện tượng Ảo giác Tự tin (Confidently Hallucinated):** Agent có thể đọc nhầm mức thu nhập $15,000,000$ VND thành $150,000,000$ VND nhưng vẫn trả về lời giải thích rất thuyết phục kèm điểm tin cậy $0.98$. Nếu hệ thống phụ thuộc hoàn toàn vào điểm số này, các hành động cấp tín dụng sai sẽ được tự động duyệt, gây thiệt hại nghiêm trọng về vốn.

### 2. Các kỹ thuật Hiệu chuẩn (Calibration) chuẩn mực trước bước Routing:

```
[Agent Raw Proposal + Conf]
            │
            ▼
┌───────────────────────────┐
│ 1. CRM Cross-Verification │ ---> Đối soát số liệu thực tế với DB
└───────────┬───────────────┘
            ▼
┌───────────────────────────┐
│ 2. Post-hoc Calibration   │ ---> Platt Scaling / Isotonic Regression
└───────────┬───────────────┘
            ▼
┌───────────────────────────┐
│ 3. Verifier Guardrail     │ ---> Rule-based Policy Engine độc lập
└───────────┬───────────────┘
            ▼
[Calibrated Routing Decision]
```

1. **Đối soát dữ liệu nguồn gốc (Fact Grounding / Database Cross-Verification):**
   - Trích xuất các thực thể dữ liệu tài chính mà agent sử dụng trong phần `reasoning` (TOI, churn probability, nợ xấu) và so khớp trực tiếp với cơ sở dữ liệu Core Banking.
   - Nếu phát hiện sai lệch dữ liệu dù chỉ 1 chữ số, hệ thống tự động ghi đè điểm tin cậy về $0.0$ và chuyển thẳng sang chế độ khẩn cấp.
2. **Kỹ thuật Hiệu chuẩn Thống kê Hậu nghiệm (Platt Scaling & Isotonic Regression):**
   - Thu thập lịch sử hàng nghìn quyết định trong `audit_log.json` gồm cặp giá trị $(c_{raw}, y)$ với $c_{raw}$ là confidence của LLM và $y \in \{0, 1\}$ là tính chính xác thực tế sau khi con người đánh giá.
   - Áp dụng hàm sigmoid logistic (**Platt Scaling**) hoặc hồi quy đơn điệu (**Isotonic Regression**) để ánh xạ $c_{raw} \rightarrow c_{calibrated}$, đảm bảo rằng khi mô hình báo $0.90$, xác suất chính xác thực sự trong thực tế đạt đúng $90\%$.
3. **Mô hình Kiểm chứng Độc lập (Independent Verifier Node):**
   - Tách rời vai trò "Đề xuất" (Proposer) và "Đánh giá" (Verifier). Một node kiểm tra độc lập chạy bằng mô hình phân loại chuyên biệt (hoặc Rule-based engine) sẽ chấm điểm rủi ro cho đề xuất của Agent, tránh việc mô hình tự chấm điểm cho chính mình.
4. **Đánh giá Độ đồng thuận (Ensemble & Self-Consistency Scoring):**
   - Cho agent thực hiện phân tích $k$ lần (với nhiệt độ $T > 0$). Tỷ lệ phần trăm các lần chạy cùng đưa ra chung một hành động và ngưỡng định lượng sẽ được dùng làm thước đo tin cậy khách quan.
5. **Duy trì Lớp bảo vệ Chính sách Cứng (Deterministic Hard Guardrails):**
   - Cho dù thuật toán AI có hoàn thiện đến đâu, các hành động liên quan đến rủi ro tài chính hoặc an ninh dữ liệu (như `increase_credit_limit`) **luôn bắt buộc phải kích hoạt Human Review thông qua Hard Policy Rules**, không cho phép bất kỳ điểm xác suất nào thay thế trách nhiệm pháp lý của con người.
