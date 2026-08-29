# **Lab 27: Xây dựng hệ thống Agent Human-in-the-Loop (HITL)**

Tập trung  
Ghi chú**0**  
Hỗ trợ  
Tiếng Việt  
[**2**](https://codelabs.vlearn.dev/profile)  
**Quay lạiTiếp**

## 3\. Chuẩn bị

Liệt kê công cụ, dữ liệu và điều kiện tối thiểu.

### Python

Yêu cầu:

Python 3.10+

Copy

### Thư viện

Cài các thư viện:

pip install langgraph langchain streamlit pydantic

Copy  
Các thư viện chính:

langgraph  
langchain  
streamlit  
pydantic

Copy

### Cấu trúc project gợi ý

day27-hitl/  
├── app.py  
├── graph.py  
├── models.py  
├── audit\_log.json  
└── requirements.txt

Copy  
Trong đó:

graph.py

Copy  
chứa:

* GraphState.  
* Agent nodes.  
* Routing.  
* Graph compilation.

models.py

Copy  
chứa:

* AuditEntry.

app.py

Copy  
chứa:

* Streamlit UI.  
* Human approval logic.  
* Resume graph logic.

audit\_log.json

Copy  
chứa:

* Audit trail.

VLearn Codelabs | Học AI thực chiến qua Lab

**Lab 27: Xây dựng hệ thống Agent Human-in-the-Loop (HITL)**  
Tập trung  
Ghi chú**0**  
Hỗ trợ  
Tiếng Việt  
[**2**](https://codelabs.vlearn.dev/profile)  
**Quay lạiTiếp**

## 4\. Thực hành

**Bước 1 \- Định nghĩa State và Audit Schema**

Graph cần một persistent state để giữ proposed action của agent trong khi chờ human approval.

Tạo một GraphState sử dụng TypedDict.

State bao gồm các key:

customer\_id  
proposed\_action  
confidence\_score  
reasoning  
human\_decision

Copy  
Ví dụ:

from typing import TypedDict

class GraphState(TypedDict):  
    customer\_id: str  
    proposed\_action: str  
    confidence\_score: float  
    reasoning: str  
    human\_decision: str | None

Copy  
GraphState cần tồn tại xuyên suốt workflow.

Ví dụ:

Agent đề xuất action  
        |  
        v  
GraphState  
        |  
        | graph tạm dừng  
        v  
Human Review  
        |  
        | cập nhật decision  
        v  
GraphState

Copy  
Tiếp theo, định nghĩa một Pydantic BaseModel có tên:

AuditEntry

Copy  
bao gồm:

timestamp  
agent\_id  
action  
confidence  
reviewer\_id  
decision

Copy  
Ví dụ:

from pydantic import BaseModel

class AuditEntry(BaseModel):  
    timestamp: str  
    agent\_id: str  
    action: str  
    confidence: float  
    reviewer\_id: str  
    decision: str

Copy  
Mục tiêu của audit schema là lưu lại đầy đủ:

Agent nào đưa ra quyết định?  
Hành động được đề xuất là gì?  
Confidence bao nhiêu?  
Ai review?  
Human quyết định gì?  
Thời điểm nào?

Copy  
---

**Bước 2 \- Implement Agent Reasoning Node**

Giả lập một agent đánh giá:

Total Operating Income (TOI)

Copy  
và:

churn probability

Copy  
của khách hàng.

Tạo một node function:

evaluate\_customer(state)

Copy  
Ví dụ:

def evaluate\_customer(state: GraphState):  
    ...

Copy  
Có thể:

* Hardcode một mock LLM output.  
* Hoặc sử dụng một prompt cơ bản để generate mock output.

Agent cần đề xuất một action.

Action có thể là:

send\_email

Copy  
cho trường hợp:

low-risk

Copy  
hoặc:

increase\_credit\_limit

Copy  
cho trường hợp:

high-risk

Copy  
Node phải output một:

confidence\_score

Copy  
trong khoảng:

0.0 \-\> 1.0

Copy  
Ví dụ output:

{  
    "proposed\_action": "send\_email",  
    "confidence\_score": 0.92,  
    "reasoning": "Customer has moderate churn probability and no high-risk financial action is required."  
}

Copy  
Hoặc:

{  
    "proposed\_action": "increase\_credit\_limit",  
    "confidence\_score": 0.96,  
    "reasoning": "Customer has high churn probability and increasing the credit limit may improve retention."  
}

Copy  
Lưu ý:

confidence\_score cao KHÔNG có nghĩa là agent được phép bypass policy.

Copy  
Hard policy rule ở bước tiếp theo có quyền override confidence.

---

**Bước 3 \- Implement Confidence Routing và Hard Rules**

Tạo một conditional edge function:

route\_action(state)

Copy  
để xác định bước tiếp theo dựa trên output của agent.

Ví dụ:

def route\_action(state: GraphState):  
    ...

Copy  
Routing phải thực hiện ba rule.

**Rule 1 \- Policy Override**

Nếu action là:

increase\_credit\_limit

Copy  
thì route thẳng đến:

execute\_high\_risk\_action

Copy  
bất kể:

confidence\_score

Copy  
là bao nhiêu.

Ví dụ:

action \= increase\_credit\_limit  
confidence \= 0.99

Copy  
vẫn phải:

Human Review

Copy  
Không được auto-execute.

Luồng:

increase\_credit\_limit  
        |  
        | hard policy rule  
        v  
execute\_high\_risk\_action  
        |  
        | interrupt\_before  
        v  
Human Review

Copy  
**Rule 2 \- Auto-Execute**

Nếu:

confidence\_score \>= 0.85

Copy  
và action là:

low-risk

Copy  
thì route đến:

execute\_low\_risk\_action

Copy  
Ví dụ:

action \= send\_email  
confidence\_score \= 0.91

Copy  
thì:

Auto Execute

Copy  
**Rule 3 \- Escalate/Suggest**

Nếu:

confidence\_score \< 0.85

Copy  
thì route đến:

execute\_high\_risk\_action

Copy  
để ép buộc human review.

Ví dụ:

action \= send\_email  
confidence\_score \= 0.82

Copy  
mặc dù action là low-risk nhưng confidence thấp hơn threshold nên:

Human Review

Copy  
Tóm tắt routing:

                    proposed\_action  
                            |  
                            v  
                \+-------------------------+  
                | increase\_credit\_limit ? |  
                \+-------------------------+  
                     | YES          | NO  
                     v              v  
                 High Risk     confidence \>= 0.85 ?  
                                      |  
                               \+------+------+  
                               |             |  
                              YES            NO  
                               |             |  
                               v             v  
                          Low Risk       High Risk

Copy  
---

**Bước 4 \- Compile Graph với Interrupts**

Đây là phần lõi của HITL architecture.

Bạn phải pause graph trước khi bất kỳ destructive action hoặc high-risk action nào diễn ra.

Khởi tạo:

MemorySaver()

Copy  
checkpointer.

Import:

from langgraph.checkpoint.memory import MemorySaver

Copy  
Khởi tạo:

memory \= MemorySaver()

Copy  
Điều này là bắt buộc.

Nếu không có persistent checkpoint, graph có thể mất customer data trong khi chờ con người review.

Build state graph và kết nối các node.

Các node có thể gồm:

evaluate\_customer  
execute\_low\_risk\_action  
execute\_high\_risk\_action

Copy  
Sau đó compile graph:

from langgraph.checkpoint.memory import MemorySaver

memory \= MemorySaver()

graph \= builder.compile(  
    checkpointer=memory,  
    interrupt\_before=\["execute\_high\_risk\_action"\]  
)

Copy  
Điểm quan trọng:

interrupt\_before=\["execute\_high\_risk\_action"\]

Copy  
có nghĩa là:

Graph KHÔNG chạy execute\_high\_risk\_action ngay.

Graph dừng TRƯỚC node đó.

Copy  
Luồng:

evaluate\_customer  
       |  
       v  
route\_action  
       |  
       v  
execute\_high\_risk\_action  
       X  
       |  
       | INTERRUPT BEFORE  
       v  
Human Review

Copy  
State phải vẫn tồn tại trong lúc graph đang tạm dừng.

---

**Bước 5 \- Xây dựng Streamlit Approval Interface**

Tạo một front-end dashboard nơi human operator review các pending actions.

Tạo:

app.py

Copy  
Setup một Streamlit app.

Ví dụ chạy:

streamlit run app.py

Copy  
Khởi tạo compiled graph trong:

session\_state

Copy  
để graph không bị tạo lại không cần thiết mỗi lần Streamlit rerun.

Sử dụng:

graph.get\_state(config)

Copy  
để lấy pending state hiện tại.

Trích xuất:

proposed\_action  
confidence\_score  
reasoning

Copy  
Render một Action Card trong Streamlit.

Ví dụ thông tin:

Customer ID: CUST001

Proposed Action:  
increase\_credit\_limit

Confidence:  
0.91

Reasoning:  
Customer has high churn probability...

Copy  
Thêm ba button:

Approve  
Reject  
Edit

Copy  
**Approve**

Human operator đồng ý với action.

Ví dụ:

human\_decision \= "approve"

Copy  
**Reject**

Human operator từ chối action.

Ví dụ:

human\_decision \= "reject"

Copy  
**Edit**

Human operator chỉnh sửa proposed action trước khi tiếp tục.

Ví dụ:

Agent:  
increase\_credit\_limit \= 50,000,000

Human Edit:  
increase\_credit\_limit \= 20,000,000

Copy  
Khi một button được click, trigger:

graph.update\_state(  
    config,  
    {"human\_decision": decision}  
)

Copy  
Sau đó invoke graph lại:

graph.invoke(None, config)

Copy  
để resume execution.

Luồng:

Graph interrupted  
       |  
       v  
Streamlit UI  
       |  
       \+-------- Approve  
       |  
       \+-------- Reject  
       |  
       \+-------- Edit  
       |  
       v  
graph.update\_state(...)  
       |  
       v  
graph.invoke(None, config)  
       |  
       v  
Resume Graph

Copy  
---

**Bước 6 \- Ghi Audit Log**

Chỉnh sửa node:

execute\_high\_risk\_action

Copy  
để kiểm tra:

state\["human\_decision"\]

Copy  
Nếu decision là:

Approve

Copy  
thì:

execute action

Copy  
Ví dụ:

increase\_credit\_limit

Copy  
được phép thực hiện.

Nếu decision là:

Reject

Copy  
thì:

abort action

Copy  
Không thực hiện proposed action.

Nếu decision là:

Edit

Copy  
thì thực hiện action sau khi đã được human operator chỉnh sửa.

Trong tất cả các trường hợp, khởi tạo một:

AuditEntry

Copy  
và append vào một file JSON cục bộ.

Ví dụ:

{  
  "timestamp": "2026-08-29T09:00:00",  
  "agent\_id": "churn-risk-agent",  
  "action": "increase\_credit\_limit",  
  "confidence": 0.94,  
  "reviewer\_id": "operator\_01",  
  "decision": "approve"  
}

Copy  
File:

audit\_log.json

Copy  
có thể có dạng:

\[  
  {  
    "timestamp": "2026-08-29T09:00:00",  
    "agent\_id": "churn-risk-agent",  
    "action": "increase\_credit\_limit",  
    "confidence": 0.94,  
    "reviewer\_id": "operator\_01",  
    "decision": "approve"  
  }  
\]

Copy  
Mục tiêu:

Mọi quyết định quan trọng phải truy vết được.

Copy  
Trong production, có thể ghi log vào:

PostgreSQL append-only database

Copy  
để tăng độ tin cậy và khả năng kiểm toán.

---

**Reflection Questions**

**Câu 1**

Ở Bước 4, chúng ta đã dùng:

interrupt\_before=\["execute\_high\_risk\_action"\]

Copy  
Nếu mục tiêu của bạn là để con người rewrite một customer retention email vừa được generate trước khi nó di chuyển đến một routing node, bạn sẽ dùng:

interrupt\_before

Copy  
hay:

interrupt\_after

Copy  
Tại sao?

---

**Câu 2**

Giả sử Streamlit UI của bạn hiện đang ép human phải review:

500 actions send\_email mỗi ngày

Copy  
vì confidence của agent bị kẹt ở:

0.82

Copy  
ngay dưới threshold:

0.85

Copy  
Hãy thay đổi cụ thể về UI/UX hoặc architecture nào bạn có thể thực hiện để ngăn chặn:

Alert Fatigue

Copy  
(Hội chứng mệt mỏi vì cảnh báo)?

---

**Câu 3**

Bạn nhận thấy agent thường xuyên tự báo confidence là:

0.95

Copy  
khi đề xuất:

increase\_credit\_limit

Copy  
nhưng nó lại thường xuyên sai về thu nhập thực tế của khách hàng.

Tại sao việc chỉ phụ thuộc vào sự tự đánh giá confidence của LLM lại nguy hiểm?

Và làm thế nào bạn có thể calibrate điểm số này trước bước routing?

VLearn Codelabs | Học AI thực chiến qua Lab

# **Lab 27: Xây dựng hệ thống Agent Human-in-the-Loop (HITL)**

Tập trung  
Ghi chú**0**  
Hỗ trợ  
Tiếng Việt  
[**2**](https://codelabs.vlearn.dev/profile)  
**Quay lạiTiếp**

## 5\. Kiểm tra kết quả

Nêu cách tự kiểm tra và lỗi thường gặp.

### Kiểm tra State

Đảm bảo GraphState có:

customer\_id  
proposed\_action  
confidence\_score  
reasoning  
human\_decision

Copy  
Kiểm tra:

\[ \] State tồn tại xuyên suốt graph  
\[ \] State không mất khi graph bị interrupt  
\[ \] human\_decision có thể được cập nhật từ Streamlit

Copy

### Kiểm tra Agent Reasoning

Chạy một customer input.

Đảm bảo agent output:

\[ \] proposed\_action  
\[ \] confidence\_score  
\[ \] reasoning

Copy  
và:

0.0 \<= confidence\_score \<= 1.0

Copy

### Kiểm tra Hard Rule

Test:

proposed\_action \= increase\_credit\_limit  
confidence\_score \= 0.99

Copy  
Kết quả bắt buộc:

Human Review

Copy  
Không được:

Auto Execute

Copy

### Kiểm tra Auto-Execute

Test:

proposed\_action \= send\_email  
confidence\_score \= 0.90

Copy  
Kết quả:

execute\_low\_risk\_action

Copy

### Kiểm tra Escalation

Test:

proposed\_action \= send\_email  
confidence\_score \= 0.82

Copy  
Kết quả:

Human Review

Copy

### Kiểm tra Interrupt

Đảm bảo graph compile với:

graph \= builder.compile(  
    checkpointer=memory,  
    interrupt\_before=\["execute\_high\_risk\_action"\]  
)

Copy  
Khi route tới high-risk action:

\[ \] execute\_high\_risk\_action chưa được chạy  
\[ \] graph ở pending state  
\[ \] state vẫn còn dữ liệu customer

Copy

### Kiểm tra Streamlit

Streamlit UI phải hiển thị:

\[ \] proposed\_action  
\[ \] confidence\_score  
\[ \] reasoning  
\[ \] Approve  
\[ \] Reject  
\[ \] Edit

Copy  
Test Approve:

Approve  
   |  
   v  
update\_state  
   |  
   v  
resume graph  
   |  
   v  
execute action

Copy  
Test Reject:

Reject  
   |  
   v  
update\_state  
   |  
   v  
resume graph  
   |  
   v  
abort action

Copy

### Kiểm tra Audit Log

Sau mỗi human decision, audit\_log.json phải có entry mới.

Entry phải chứa:

timestamp  
agent\_id  
action  
confidence  
reviewer\_id  
decision

Copy  
Đảm bảo:

\[ \] Approve được log  
\[ \] Reject được log  
\[ \] Edit được log  
\[ \] Không overwrite audit history cũ

Copy

### Lỗi thường gặp

**Graph mất state sau khi interrupt**

Kiểm tra có dùng:

MemorySaver()

Copy  
và truyền vào:

checkpointer=memory

Copy  
hay chưa.

**High-risk action chạy trước khi human review**

Kiểm tra:

interrupt\_before=\["execute\_high\_risk\_action"\]

Copy  
không phải interrupt sau khi action đã được thực hiện.

**Hard rule bị confidence override**

Sai:

confidence \= 0.99  
\-\> auto execute increase\_credit\_limit

Copy  
Đúng:

increase\_credit\_limit  
\-\> luôn human review

Copy  
Hard policy phải được kiểm tra trước confidence threshold.

**Streamlit bấm button nhưng graph không tiếp tục**

Kiểm tra:

graph.update\_state(config, ...)

Copy  
và sau đó:

graph.invoke(None, config)

Copy  
để resume graph.

**Pending state không lấy được**

Kiểm tra:

graph.get\_state(config)

Copy  
và config phải dùng cùng thread\_id với lần invoke trước đó.

**Audit log bị ghi đè**

Không ghi một object mới đè lên toàn bộ lịch sử.

Cần:

1. Đọc audit entries hiện có.  
2. Append AuditEntry mới.  
3. Ghi lại danh sách.

Trong production nên dùng append-only database.

VLearn Codelabs | Học AI thực chiến qua Lab

# **Lab 27: Xây dựng hệ thống Agent Human-in-the-Loop (HITL)**

Tập trung  
Ghi chú**0**  
Hỗ trợ  
Tiếng Việt  
[**2**](https://codelabs.vlearn.dev/profile)  
**Quay lạiTiếp**

## 5\. Kiểm tra kết quả

Nêu cách tự kiểm tra và lỗi thường gặp.

### Kiểm tra State

Đảm bảo GraphState có:

customer\_id  
proposed\_action  
confidence\_score  
reasoning  
human\_decision

Copy  
Kiểm tra:

\[ \] State tồn tại xuyên suốt graph  
\[ \] State không mất khi graph bị interrupt  
\[ \] human\_decision có thể được cập nhật từ Streamlit

Copy

### Kiểm tra Agent Reasoning

Chạy một customer input.

Đảm bảo agent output:

\[ \] proposed\_action  
\[ \] confidence\_score  
\[ \] reasoning

Copy  
và:

0.0 \<= confidence\_score \<= 1.0

Copy

### Kiểm tra Hard Rule

Test:

proposed\_action \= increase\_credit\_limit  
confidence\_score \= 0.99

Copy  
Kết quả bắt buộc:

Human Review

Copy  
Không được:

Auto Execute

Copy

### Kiểm tra Auto-Execute

Test:

proposed\_action \= send\_email  
confidence\_score \= 0.90

Copy  
Kết quả:

execute\_low\_risk\_action

Copy

### Kiểm tra Escalation

Test:

proposed\_action \= send\_email  
confidence\_score \= 0.82

Copy  
Kết quả:

Human Review

Copy

### Kiểm tra Interrupt

Đảm bảo graph compile với:

graph \= builder.compile(  
    checkpointer=memory,  
    interrupt\_before=\["execute\_high\_risk\_action"\]  
)

Copy  
Khi route tới high-risk action:

\[ \] execute\_high\_risk\_action chưa được chạy  
\[ \] graph ở pending state  
\[ \] state vẫn còn dữ liệu customer

Copy

### Kiểm tra Streamlit

Streamlit UI phải hiển thị:

\[ \] proposed\_action  
\[ \] confidence\_score  
\[ \] reasoning  
\[ \] Approve  
\[ \] Reject  
\[ \] Edit

Copy  
Test Approve:

Approve  
   |  
   v  
update\_state  
   |  
   v  
resume graph  
   |  
   v  
execute action

Copy  
Test Reject:

Reject  
   |  
   v  
update\_state  
   |  
   v  
resume graph  
   |  
   v  
abort action

Copy

### Kiểm tra Audit Log

Sau mỗi human decision, audit\_log.json phải có entry mới.

Entry phải chứa:

timestamp  
agent\_id  
action  
confidence  
reviewer\_id  
decision

Copy  
Đảm bảo:

\[ \] Approve được log  
\[ \] Reject được log  
\[ \] Edit được log  
\[ \] Không overwrite audit history cũ

Copy

### Lỗi thường gặp

**Graph mất state sau khi interrupt**

Kiểm tra có dùng:

MemorySaver()

Copy  
và truyền vào:

checkpointer=memory

Copy  
hay chưa.

**High-risk action chạy trước khi human review**

Kiểm tra:

interrupt\_before=\["execute\_high\_risk\_action"\]

Copy  
không phải interrupt sau khi action đã được thực hiện.

**Hard rule bị confidence override**

Sai:

confidence \= 0.99  
\-\> auto execute increase\_credit\_limit

Copy  
Đúng:

increase\_credit\_limit  
\-\> luôn human review

Copy  
Hard policy phải được kiểm tra trước confidence threshold.

**Streamlit bấm button nhưng graph không tiếp tục**

Kiểm tra:

graph.update\_state(config, ...)

Copy  
và sau đó:

graph.invoke(None, config)

Copy  
để resume graph.

**Pending state không lấy được**

Kiểm tra:

graph.get\_state(config)

Copy  
và config phải dùng cùng thread\_id với lần invoke trước đó.

**Audit log bị ghi đè**

Không ghi một object mới đè lên toàn bộ lịch sử.

Cần:

1. Đọc audit entries hiện có.  
2. Append AuditEntry mới.  
3. Ghi lại danh sách.

Trong production nên dùng append-only database.

VLearn Codelabs | Học AI thực chiến qua Lab

