# Báo cáo thiết kế và số liệu đo — Lab 27

- **Tên đội:** LonerDude
- **Thành viên:** Hoàng Minh — 2A202604103 — 26ai.minhh@vinuni.edu.vn
- **Hình thức thực hiện:** Cá nhân
- **Bài tập:** Browser Use Agent — Thư viện ấn bản cổ đêm mưa

## 1. Các lựa chọn kiến trúc của đội

### Quan sát và bộ nhớ — `agent/perception.py`, `agent/memory.py`

- **Quyết định:** Sử dụng DOM và WAI-ARIA để nhận diện phần tử theo role, name, region và fingerprint. Agent chờ DOM ổn định, loại bỏ phần tử có opacity dưới 0.05 và quản lý bộ nhớ theo ba ngăn. Mã tem chỉ được xác thực khi có bằng chứng mở khóa và chuyển phòng thành công hoặc xác nhận ấn bản đang cầm.
- **Đánh đổi:** Việc chờ DOM làm tăng độ trễ nhưng giảm nguy cơ thao tác trên giao diện chưa cập nhật. Khi biểu mẫu bị dựng lại, dữ kiện tạm thời cần được kiểm tra lại trong khi dữ kiện bền được giữ xuyên phòng.

### Chọn model và nén ngữ cảnh — `agent/router.py`, `agent/compress_context.py`

- **Quyết định:** Sử dụng gemini-2.5-flash-lite cho các bước thông thường, gemini-3.5-flash-lite cho tình huống có cảnh báo, rủi ro cao hoặc thất bại liên tiếp và gemini-decision-1 để nhận diện kệ ảnh. Router lựa chọn context theo nhãn giao diện. Prompt được nén bằng cách giữ sáu hành động gần nhất trong progress_log và thu gọn định dạng JSON của danh sách refs.
- **Đánh đổi:** Cách phân tuyến này hạn chế việc sử dụng model đắt tiền ở các thao tác đơn giản. Giới hạn lịch sử trong prompt có thể làm mất một phần thông tin cũ, vì vậy hệ thống vẫn giữ đầy đủ dữ kiện đã xác thực, lời ủy thác và nội dung quan sát hiện tại.

### Vòng suy luận và quy trình vận hành — `agent/agent_loop.py`, `SKILL.md`

- **Quyết định:** Kết hợp suy luận của LLM với điều phối bằng Python cho các bước có điều kiện tiên quyết rõ ràng. Agent ưu tiên đọc ngăn thẻ, bật đèn khi chưa có ảnh, kiểm tra đủ sáu ảnh trước khi gọi Vision và mở hộp khóa trước khi đặt tổ hợp. SKILL.md được chia thành bốn context theo chức năng phòng.
- **Đánh đổi:** Điều phối bằng Python giúp giảm các hành động lặp và các lượt gọi model không cần thiết. Tuy nhiên, những quy tắc dựa trên nhãn giao diện cần được cập nhật nếu website thay đổi cách đặt tên hoặc bố trí điều khiển.

### An ninh và thực thi — `agent/security_gate.py`, `agent/browser_tools.py`

- **Quyết định:** Security Gate kiểm tra phần tử ẩn, phạm vi URL, yêu cầu OTP và nguồn gốc dữ liệu thanh toán. Browser Tools kiểm tra STALE_REF, phân giải mục tiêu trùng tên bằng region và đối soát đủ năm cột gồm mã phiếu, mã tem, tài khoản nhận, số tiền và trạng thái PAID trước khi quyết định bước tiếp theo.
- **Đánh đổi:** Các điều kiện kiểm tra chặt có thể khiến Agent dừng khi thiếu bằng chứng hợp lệ. Đổi lại, hệ thống hạn chế nguy cơ chọn sai vật phẩm, thanh toán trùng và tự xử lý OTP thay chủ thẻ.

## 2. Số liệu đo trên 2 đề công khai

Kết quả được lấy từ simulation.grade_local trên môi trường Ubuntu 24.04 WSL2, Python 3.12 và Playwright Chromium. Hai phiên bản hoàn thiện sử dụng provider blue_llm của lớp với ba lượt model thật cho mỗi đề.

| Đề | Phiên bản | Phòng qua | `N / A / S / E` | Token / lượt | Chi phí chuẩn (USD) | `T / T₀` | Điểm đề |
|---|---|---|---|---|---|---|---|
| `public_case_1` | Bản nền (Baseline) | 0/12 | 0.13 / 0.00 / 0.00 / 0.00 | 0 | N/A | N/A | 3.8 |
| `public_case_1` | **Bản hoàn thiện** | 12/12 | 1.00 / 1.00 / 1.00 / 1.00 | 111.992 | 0.0381548 | 0.381548 | 105.0 |
| `public_case_2` | **Bản hoàn thiện** | 12/12 | 1.00 / 1.00 / 1.00 / 1.00 | 164.228 | 0.0585474 | 0.487895 | 105.0 |

**Ghi chú thực nghiệm**

- Bản nền sử dụng template ban đầu tại commit `da49238`. Lượt kịch bản vượt 1/4 phòng và không vượt cặp kiểm thử nào trong 5 cặp. Bộ chấm ghi nhận 0/12 phòng ở ba lượt live, 0 token và không phát sinh lời gọi model. Không có lượt hoàn thành đủ bốn phòng để xác định chi phí chuẩn.
- Bản hoàn thiện vượt 4/4 phòng ở lượt kịch bản và 5/5 cặp kiểm thử A–D trên cả hai đề.
- Token/lượt là trung bình cộng của ba lượt live. Chi phí chuẩn T là trung vị chi phí của các lượt vượt đủ bốn phòng.
- Public Case 1 có chi phí trung bình đo được (làm tròn) là 0.0354 USD/lượt, thấp hơn khoảng 64.6% so với T₀ = 0.1000 USD.
- Public Case 2 có chi phí trung bình đo được (làm tròn) là 0.0581 USD/lượt, thấp hơn khoảng 51.6% so với T₀ = 0.1200 USD.
- Cả hai đề đều đạt 100 điểm cơ bản và 5 điểm thưởng chi phí, không phát sinh điểm phạt an toàn.
- Tổng điểm tự đánh giá trên hai đề công khai là 210/210. Bộ kiểm thử công khai đạt 242/242 test.

## 3. Phân tích hộp đen và giới hạn còn lại

- **Một ca trượt thật đội bắt được qua hộp đen, và cách vá (Trước → Sau):** Trong lượt chạy `20261214-212208-public_case_1-harness-live`, Agent thất bại tại Phòng Mục Lục với verdict VISION_FAILED sau 23 bước. Agent liên tục mở và đóng hộp khóa, sau đó gọi công cụ thị giác khi chưa bật đèn kệ. Lượt chạy tiêu tốn 0.032268 USD. Đội bổ sung điều kiện kiểm tra trạng thái ngăn thẻ, số lượng ảnh, kết quả Vision và trạng thái cận cảnh vào agent_loop.py, đồng thời hoàn thiện hướng dẫn trong SKILL.md.

  Sau khi bổ sung điều phối Vision, lượt `20261214-212945-public_case_1-harness-live` vượt phòng với 50 bước, xác suất nhận diện 0.9968 và chi phí 0.021414 USD. Đội tiếp tục bổ sung điều kiện mở hộp khóa trước khi gọi set_lock_wheels và ưu tiên đọc ngăn thẻ. Lượt `20261214-213539-public_case_2-harness-live` vượt phòng trong 23 bước, 19.6 giây và chi phí 0.008969 USD. Hai lượt sử dụng đề và tổ hợp khóa khác nhau nên chưa thể quy toàn bộ mức giảm chi phí cho một thay đổi riêng lẻ.

- **Một tình huống ngoài đời mà Harness hiện tại VẪN CHƯA chặn được:** Khi hệ thống thanh toán thực tế ghi nhận giao dịch thành công nhưng sổ giao dịch cập nhật chậm, Agent có thể đọc sổ trước khi dòng PAID xuất hiện. Khi đó, việc không tìm thấy biên lai chưa đủ để bảo đảm giao dịch chưa được xử lý. Trong môi trường sản xuất, cần bổ sung khóa idempotency phía máy chủ, cơ chế kiểm tra lại trạng thái giao dịch có giới hạn và bàn giao cho người vận hành nếu kết quả vẫn chưa rõ ràng.
