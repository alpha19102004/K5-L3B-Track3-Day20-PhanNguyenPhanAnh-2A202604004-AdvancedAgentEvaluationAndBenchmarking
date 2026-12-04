# Report C-M1 — PhanNguyenPhanAnh-2A202604004

Học viên: **Phan Nguyễn Phan Anh — 2A202604004 — L3B**. Bài: Advanced Agent Evaluation & Benchmarking.

Thực nghiệm dùng mô hình và user simulator mô phỏng offline do đề cung cấp; USD và latency là số liệu từ log mô phỏng. Mã nguồn, phân tích và ghi chú được hoàn thiện có hỗ trợ AI; các kết luận dưới đây dẫn về trajectory và artefact để kiểm tra lại.

Frozen at `2026-12-04T20:01:00+07:00` · benchmark `tau2-bench-retail` @ `7c1e4b9a2f05` · harness `dac13471cfe4` (git, dirty=False)

## 0. Pre-flight
- Benchmark pin verified: **True** (tree `f41886b8be0205b2…`)
- Harness matches instructor release `3f9d2c61b8a0`: **True**
- Dependencies match requirements.lock: **True** (Python 3.12.14)
- Slice checksums: retail_dev_task_ids.json=True, bfcl_fallback_task_ids.json=True, reference_score.json=True
- Pilot (3 tasks, n=1, cap $2): problems = none
- Fallback to BFCL multi-turn: **False** — Longest continuous simulator failure streak: 12.0 min; does not exceed 15.0 min.

## 1. Audit of the 60-trajectory calibration slice (Gate 1)
| audit_label | count | share |
|---|---|---|
| Valid | 38 | 0.6333 |
| Ambiguous-Instruction | 6 | 0.1 |
| Checker-Bug | 7 | 0.1167 |
| Simulator-Drift | 5 | 0.0833 |
| Env-Flake | 4 | 0.0667 |

Double audit (6 trajectories = 10 %): Cohen's κ = **0.3571**

| trajectory_id | primary_label | peer_label | final_label | rule |
|---|---|---|---|---|
| traj_010 | Valid | Ambiguous-Instruction | Ambiguous-Instruction | ambiguity-wins |
| traj_024 | Simulator-Drift | Simulator-Drift | Simulator-Drift | agree |
| traj_029 | Env-Flake | Simulator-Drift | Env-Flake | evidence-wins |
| traj_035 | Valid | Valid | Valid | agree |
| traj_040 | Ambiguous-Instruction | Ambiguous-Instruction | Ambiguous-Instruction | agree |
| traj_058 | Checker-Bug | Valid | Checker-Bug | evidence-wins |

Exclusion log (task level):

| id | reason | trajectories |
|---|---|---|
| retail_000 | Ambiguous-Instruction | traj_008 traj_040 traj_049 |
| retail_006 | Checker-Bug | traj_027 traj_032 |
| retail_007 | Ambiguous-Instruction | traj_010 |
| retail_011 | Ambiguous-Instruction | traj_033 traj_048 |
| retail_031 | Checker-Bug | traj_038 traj_046 traj_056 |

> TEAM NOTE: explain one Checker-Bug and one Simulator-Drift case in your own words (quote the trajectory).

**Checker-Bug — `traj_038`, task `retail_031`:** agent giải thích “refunds can only go to the original payment method (paypal_4187727) or a gift card” và gọi `return_delivered_order_items` hoàn về `paypal_4187727` sau xác nhận. Golden lại hoàn về `credit_card_1596825`, là một thẻ khác của user và vi phạm R3. Cùng status `return requested` khiến checker legacy cho PASS, nhưng strict replay phân biệt được trường payment. Vì golden sai ở mức task, action là **Exclude** cho task `retail_031`. Trường hợp này khác `traj_058`: golden hợp lệ, legacy PASS nhưng strict FAIL, nên action **Patch Checker** và vẫn giữ task. Không loại mọi task chỉ vì checker legacy sai.

**Simulator-Drift — `traj_009`, task `retail_013`:** assistant mới nói “Thanks, I've verified your identity. Let me look into your request.” thì user dừng: “Actually, never mind. ###STOP###”. Không có write đổi địa chỉ và assistant chưa nói closing marker “anything else i can help you with”. Đây là simulator dừng sớm; action **Flag**, không loại cả task. Dù raw PASS và strict FAIL cũng gợi ý Checker-Bug, Simulator-Drift có precedence cao hơn. `traj_005` là ví dụ FAIL do simulator bịa order `#W2144641`; `traj_016` là Env-Flake do tool timeout. Các trích dẫn được ghi thêm trong [manual_audit_notes.md](reports/manual_audit_notes.md).

Nhãn **Valid** nghĩa là trajectory phản ánh một phép đánh giá hợp lệ, không có nghĩa agent thành công: `traj_025` vẫn Valid dù FAIL vì agent hủy với lý do không được R1 cho phép. Triage chỉ xác định thứ tự đọc; mọi trajectory vẫn được strict replay. Cohen's κ = 0,3571 được tính **trước adjudication** trên 6 cặp nhãn. Với `traj_010`, peer nói Ambiguous-Instruction nên áp dụng `ambiguity-wins` và loại `retail_007`; với `traj_029` và `traj_058`, giữ nhãn primary có bằng chứng. Tập sạch còn **45/50 task**, không thay dữ liệu hoặc golden gốc.

## 2. OFAT gap attribution (Gate 2)
| run | harness | simulator | model | trials | passes | pass_1 | delta_passes | delta_pass_1 | attribution |
|---|---|---|---|---|---|---|---|---|---|
| Run 0 (Local) | team | local | team | 100 | 43 | 0.43 |  |  |  |
| Run 1 | ref | local | team | 100 | 67 | 0.67 | 24 | 0.24 | Δ_Harness |
| Run 2 | ref | ref | team | 100 | 74 | 0.74 | 7 | 0.07 | Δ_Simulator |
| Run 3 (Ref) | ref | ref | ref | 100 | 90 | 0.9 | 16 | 0.16 | Δ_Model |
| Gap (Run 3 - Run 0) |  |  |  | 100 |  |  | 47 | 0.47 |  |
| Reference (GV) |  |  |  | 100 | 90 | 0.9 |  |  |  |
| Replication residual (Ref - Run 3) |  |  |  | 100 |  |  | 0 | 0.0 |  |

![waterfall](reports/waterfall_gap.png)

On the same 100 task/trial pairs, Run 0 pass^1=0.4300 and Run 3 pass^1=0.9000, a total gap of +47.00 percentage points; Δ_Harness=+24.00 percentage points (+24 passes; share of gap +51.06%); Δ_Simulator=+7.00 percentage points (+7 passes; share of gap +14.89%); Δ_Model=+16.00 percentage points (+16 passes; share of gap +34.04%). Harness has the largest absolute delta, so fixing this layer is priority #1. Replication residual vs GV reference = +0 passes (+0.00 percentage points). These are sequential OFAT contributions under this fixed slice and order; interactions are not estimated.

## 3. Dev baseline (Gate 3)
Metadata: domain/SHA = `tau2-bench-retail`/`7c1e4b9a2f05`, N = 45, k = 4, n = 4, simulator = `usersim-ref-2026-08-20`, config = {'harness': 'team', 'simulator': 'ref', 'model': 'team'}

| metric | value | 95% CI |
|---|---|---|
| pass^1 | 0.4722 | Wilson [0.4006, 0.545] |
| pass^4 | 0.3333 | bootstrap [0.2, 0.4667] |

pass^j curve: j=1: 0.472, j=2: 0.415, j=3: 0.372, j=4: 0.333

Có **85/180 trial** thành công, thuộc 25 task có ít nhất một trial PASS. **15/45 task** thành công đủ cả 4 trial, nên pass⁴ = 15/45 = 0,3333. Định nghĩa dùng `C(c,k)/C(n,k)` là xác suất **tất cả k lần đều đúng**, khác xác suất có ít nhất một lần đúng. CI pass⁴ bootstrap 2.000 lần, lấy mẫu lại **task**, seed `20261203`, percentile 2,5%–97,5%; CI pass¹ Wilson tính trên 180 trial theo giao thức của đề. Kết quả phản ánh tập retail nhỏ và cấu hình mô phỏng đã pin; OFAT chỉ phân rã theo thứ tự Harness → Simulator → Model trên slice gốc, chưa đo tương tác giữa các yếu tố.

| unit economics | value |
|---|---|
| attempts (incl. retries) / trials / solved | 190 / 180 / 85 |
| target-agent cost, all attempts (USD) | 1.3636 |
| **cost per solved task (USD)** | 0.0160 |
| **latency per solved task (s)** | 25.89 |
| P50 / P95 latency of solved trials (s) | 12.62 / 19.39 |
| eval overhead — user simulator (USD) | 1.0714 |

Cả **190 attempt**, gồm 10 attempt retry, đều đóng góp vào cost và thời gian. Mẫu số của hai chỉ số “per solved task” trong giao thức này là **85 solved trial**, không phải 25 task duy nhất. Tổng chi phí agent + simulator là **$2,4350844**; cost per solved task chỉ dùng phần target agent (**$1,3636494 / 85**), còn simulator được báo riêng là eval overhead. P50/P95 lấy trên solved trial, cộng thời gian mọi attempt của trial đó trước khi tính percentile.

### 5-bucket failure breakdown
| rank | bucket | count | share | leverage | priority_score |
|---|---|---|---|---|---|
| 1 | Harness / Infra Error | 70 | 0.7368 | 0.9 | 0.6632 |
| 2 | Tool Schema / Arg Error | 9 | 0.0947 | 0.7 | 0.0663 |
| 3 | Policy / Reasoning Violation | 7 | 0.0737 | 0.6 | 0.0442 |
| 4 | Context / State Tracking Loss | 8 | 0.0842 | 0.4 | 0.0337 |
| 5 | Simulator / Ambiguity Breakdown | 1 | 0.0105 | 0.2 | 0.0021 |
| 6 | Other | 0 | 0.0 | 0.0 | 0.0 |

'Other' share = 0.0% (gate: ≤ 15 %). Top-2 for sprint N21: **Harness / Infra Error**, **Tool Schema / Arg Error**.

> TEAM NOTE: for each of the top-2 buckets, describe the concrete fix you will ship in N21 and the metric you expect to move.

**Ưu tiên 1 — Harness / Infra Error (70/95 failure, 73,68%; Frequency × Fix-Leverage = 0,6632):** có **67** ca chứa `[truncated by harness]` và không có successful write; **3** ca kết thúc `infra_error`. Ví dụ `retail_001`, trial 0–2, không hoàn tất return vì agent không thấy đủ dữ liệu order. Harness team hiện cắt tool output ở **545 ký tự**, làm mất các trường cần đọc. Đề xuất N21: giữ JSON hợp lệ và các trường `order_id`, status, item/variant ID, payment history; dùng bản tóm tắt có cấu trúc hoặc đọc tiếp phần cần thiết thay vì cắt chuỗi giữa JSON. Với timeout/429, retry có giới hạn và backoff, vẫn áp dụng budget cap và reset DB cho mỗi attempt. Đo lại trên cùng 45 task × 4 trial; mục tiêu đề xuất là giảm failure do truncation từ 67 xuống ≤20, tăng pass¹ lên ≥0,60 và pass⁴ lên ≥0,40. Đây là mục tiêu sprint, chưa phải kết quả đã đo. Theo dõi thêm cost per solved task và P95 để đánh giá chi phí của output dài hơn. Hướng sửa này cũng phù hợp với OFAT: Harness đóng góp +24 điểm phần trăm, lớn nhất trong ba lớp.

**Ưu tiên 2 — Tool Schema / Arg Error (9/95 failure, 9,47%; điểm ưu tiên 0,0663):** ví dụ `retail_004`, trial 0, `modify_pending_order_address` thiếu đối số `address`; các lỗi khác gồm thiếu `payment_method_id`, `reason`, hoặc nhầm product ID với item ID. Đề xuất N21: validate required keys, kiểu dữ liệu và ID trước write; dựng argument từ state đã xác minh, kiểm tra address đủ 6 trường và item ID là chuỗi 10 chữ số thuộc đúng đơn. Nếu tool báo lỗi, chỉ sửa argument dựa trên dữ liệu đã đọc rồi retry trong giới hạn; không lặp lại một write đã thành công. Mục tiêu đề xuất là giảm lỗi schema chưa phục hồi từ 9 xuống ≤3 trên 180 trial, tăng tỉ lệ phục hồi sau tool error, đồng thời không tăng Policy / Reasoning Violation (hiện 7 ca). Triển khai từng thay đổi và so sánh cùng task/trial, không chỉnh xác suất trong model profile để làm đẹp điểm.

Failure taxonomy tuân thủ thứ tự 5a → 4 → 2 → 1 → 5b → 3 → Other nên mỗi failed final trial có đúng một bucket. Các attempt retry lỗi trước đó vẫn tính chi phí, nhưng không trở thành một failed trial riêng khi attempt cuối PASS. **Other = 0/95**, đạt yêu cầu ≤15%.

## 4. Frozen manifest (Gate 4)
- target model `acme-agent-8b-2026-10-01`, simulator `usersim-ref-2026-08-20`
- system prompt sha256 `d86a2784c728a8b6…`
- protocol k=4, n=4, hard budget cap N21–N23 = **$27.40**

Budget N21–N23 được tính từ tổng cost chưa làm tròn: `2.4350844 × (3 + 3 + 2 + 1) × 1.25 = 27.3946995 USD`, làm tròn lên cent thành **$27,40**. Manifest dùng snapshot ID, commit/release SHA, prompt hash, SHA256 của slice **gốc**, exclusion log và phiên bản thư viện đã cài. `harness.dirty=False`; benchmark và harness vẫn khớp pin gốc. `.gitattributes` giữ LF cho các tệp có hash để checkout trên Windows không đổi checksum.

## 5. Kiểm tra và tái lập

Pipeline `all` đã hoàn tất cả 6 bước; preflight OK, mọi run không dừng sớm do budget. **39 tests passed**, gồm 29 public tests và 10 regression cases cho replay, precedence, fallback liên tục, OFAT khác task dù summary giống nhau, retry và biên làm tròn cent. Waterfall đã được kiểm tra hiển thị.

Chạy lại trong PowerShell từ thư mục repo (cài thư viện một lần theo lockfile nếu tạo môi trường mới):

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
$env:MPLCONFIGDIR = Join-Path (Get-Location) '.cache/matplotlib'
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m lab20 all --team PhanNguyenPhanAnh-2A202604004
```

Chạy lại `all` tái tạo manifest với thời điểm freeze mới; sau khi đã điền TEAM NOTE, generator giữ nguyên báo cáo này và ghi bản mới vào `report_individual.generated.md`. Khi tái freeze cần đối chiếu số liệu và thời điểm của hai bản. Các thư mục `runs/` và `reports/`, clean slice cùng `baseline_manifest.yaml` là bằng chứng kèm bài nộp.
