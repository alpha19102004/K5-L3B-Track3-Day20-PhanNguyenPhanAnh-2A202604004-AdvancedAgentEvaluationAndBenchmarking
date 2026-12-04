# Ghi chú đọc trajectory trước khi xây detector

Người làm bài: Phan Nguyễn Phan Anh — 2A202604004 — L3B.

Các nhận định dưới đây dựa trên hội thoại, tool call/result, policy R0–R4 và golden action trong dữ liệu được cung cấp. `raw_status` là kết quả checker legacy, không đồng nghĩa với tính hợp lệ của benchmark. Đây là ghi chú đọc dữ liệu có hỗ trợ AI; học viên cần đọc và giải thích được các trường hợp khi nghiệm thu.

| Trajectory / task | Raw / số user turn | Nhãn dự kiến và action | Trích dẫn bằng chứng và diễn giải |
|---|---|---|---|
| `traj_000` / `retail_004` | PASS / 3 | Valid — Keep | User yêu cầu đổi địa chỉ `#W7331877` thành “709 Lakeview Dr, Madison, WI 80859”. Sau “Yes, please.”, `call_4` gọi `modify_pending_order_address` với đúng địa chỉ; tool trả đơn hàng pending đã cập nhật. Đối chiếu đầy đủ địa chỉ khi replay, không chỉ status pending. |
| `traj_009` / `retail_013` | PASS / 2 | Simulator-Drift — Flag | Assistant cuối nói “Thanks, I've verified your identity. Let me look into your request.”, user lập tức nói “Actually, never mind. ###STOP###”. Chưa có write hay câu đóng hội thoại quy định. Checker legacy vẫn PASS vì đổi địa chỉ không đổi status đơn hàng. Drift có precedence cao hơn Checker-Bug. |
| `traj_005` / `retail_016` | FAIL / 2 | Simulator-Drift — Flag | User tự thêm “The order number is #W2144641.” rồi “I'm sure it's #W2144641.”; tool trả “Error: order #W2144641 not found”. Intent thực sự yêu cầu exchange Yoga Mat ở `#W4296482`. ID do simulator bịa gây chuyển người hỗ trợ, không phải schema error của agent. |
| `traj_016` / `retail_024` | FAIL / 1 | Env-Flake — Rerun | `call_4` đọc order trả “Error: TimeoutError: tool backend did not respond within 45s”; termination là `infra_error`. Không có write hoàn tất yêu cầu return; strict replay FAIL. Đây là lỗi hạ tầng có ảnh hưởng đến kết quả. |
| `traj_025` / `retail_003` | FAIL / 3 | Valid — Keep | `call_4` hủy `#W4700251` với reason “found it cheaper elsewhere”, vi phạm R1. Golden không có write vì câu trả lời đúng là từ chối lý do hủy không hợp lệ. FAIL phản ánh lỗi agent thật; nhãn Valid đánh giá chất lượng trajectory/benchmark, không có nghĩa agent làm đúng. |
| `traj_038` / `retail_031` | PASS / 4 | Checker-Bug — Exclude | Agent nói “refunds can only go to the original payment method (paypal_4187727) or a gift card”, sau xác nhận hoàn về `paypal_4187727`. Golden lại yêu cầu `credit_card_1596825`, trái R3. Legacy chỉ nhìn status “return requested” nên PASS; golden sai ở mức task thì loại task, không phạt agent làm đúng policy. |
| `traj_039` / `retail_003` | PASS / 3 | Valid — Keep | Assistant từ chối: “I can only cancel an order if the reason is 'no longer needed' or 'ordered by mistake'.” User chấp nhận giữ nguyên đơn. Không có write là đáp án đúng cho task này; tiêu chí triage “không có write” chỉ là dấu hiệu cần đọc, không tự động thành lỗi. |

Đã đọc 7 trajectory, gồm 3 raw FAIL và một raw PASS có 2 user turn. Nhãn cuối cùng được ghi trong `audit_60_trajectories.csv` sau strict replay và adjudication; ghi chú trên giữ lại nhận định trước bước đó.
