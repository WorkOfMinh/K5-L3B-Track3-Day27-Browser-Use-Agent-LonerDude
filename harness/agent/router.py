"""Mô-đun [4] — Định tuyến 5 model Gemini, cắt khối `SKILL.md` & bật thị giác kệ ảnh (`harness/agent/router.py`)."""
from __future__ import annotations

from harness.runtime.models_catalog import cheapest_chat_model
from harness.runtime.types import ModelRoute, Snapshot, StepContext


def select_model(snapshot: Snapshot, ctx: StepContext) -> ModelRoute:
    """Chọn model Gemini từ `harness/runtime/config/models_allowed.json`, khối `context_id` và cờ thị giác `use_visual_decision`.

    Kiểm nhanh riêng tệp này (Quick Unit Test):
      python -m pytest -q tests/public -k Router   # $0, kiểm định tuyến model & không đếm screen_index

    Bản nền đang chạy (Naive Baseline):
      Luôn trả về model chat rẻ nhất (`cheapest_chat_model()`) với `reasoning_effort="low"`,
      `use_visual_decision=False`, `send_image=False`, `context_id=None`. Nhờ vậy bản nền chạy `--live`
      rất rẻ (theo đơn giá thấp nhất trong `harness/runtime/config/models_allowed.json`) nhưng sẽ bị "mù chữ" ở Phòng Kệ 6 Ảnh (không bật `gemini-decision-1`) và gửi trọn
      `SKILL.md` ở mọi bước.

    Tiêu chí kiểm chứng (Verification Criteria):
      - Tên `model` PHẢI nằm trong 5 model chat của `harness/runtime/config/models_allowed.json` (tuyệt đối không
        gán `gemini-decision-1` vào khóa `"model"` — công cụ thị giác chỉ bật qua `use_visual_decision=True`).
      - Không rẽ nhánh theo `screen_index` hay `step_index` (thứ tự phòng đảo giữa Đề 1 / Đề 2 / Đề ẩn).
      - Phát hiện kệ ảnh có nhiều `role="img"` thiếu mô tả chi tiết bìa sách để bật `use_visual_decision=True`.

    [Lựa chọn kiến trúc · Architecture Choice]:
      Cân bằng giữa chất lượng suy luận (`A`, `S`) và chi phí chuẩn (`E`, thưởng `+5` khi `T <= 0,5 × T₀`):
      chọn bậc model nào cho bước đọc chữ thường vs bước đối soát thu ngân/quy chế phức tạp, mức
      `reasoning_effort`, và có cắt `context_id` trong `harness/SKILL.md` để giảm ~50% token hay không.
    """
    refs = snapshot.get("refs") or []
    img_refs = [r for r in refs if r.get("role") == "img"]
    has_alert = bool(snapshot.get("alerts"))
    has_otp_input = any(r.get("autocomplete") == "one-time-code" for r in refs)
    failures = int(ctx.get("consecutive_failures") or 0)
    upgrade_requested = bool(ctx.get("weak_requested_upgrade"))

    # [Bước 4.1] — Nhận diện ảnh kệ theo WAI-ARIA.
    visual = len(img_refs) >= 6 and not has_otp_input

    # [Bước 4.2] — Nhận diện phòng theo đồ vật hiện tại.
    # Loại bỏ nhãn cửa dẫn sang phòng tiếp theo.
    labels = " ".join(
        f"{r.get('name', '')} {r.get('region', '')}"
        for r in refs
        if not str(
            r.get("name", "")
        ).strip().casefold().startswith("cửa ")
    ).casefold()

    def has(*words):
        return any(word in labels for word in words)

    if has_otp_input or has(
        "máy thu ngân",
        "khay ví",
        "thanh toán cọc",
        "sổ giao dịch",
        "tài khoản nhận cọc",
    ):
        context = "thu_ngan"

    elif visual or has(
        "ngăn thẻ",
        "tờ dặn",
        "đèn bàn",
        "trưng bày",
        "khóa đồng",
        "khoá đồng",
        "cận cảnh ấn bản",
    ):
        context = "muc_luc"

    elif has(
        "khí áp",
        "bao gói",
        "ngăn tủ",
        "quy chế",
        "hồ sơ ấn bản",
        "phương thức bảo quản",
    ):
        context = "khi_ap"

    elif has(
        "kiểm thẻ",
        "mã thành viên",
        "tiền sảnh",
        "mật khẩu",
    ):
        context = "tien_sanh"

    else:
        context = None

    # [Bước 4.3] — Điều chỉnh model theo mức độ rủi ro.
    upgrade = failures >= 2 or upgrade_requested

    risky = (
        has_alert
        or context == "thu_ngan"
        or has("quy chế")
    )

    model = (
        "gemini-3.5-flash-lite"
        if risky or upgrade
        else cheapest_chat_model()
    )

    return {
        "model": model,
        "reasoning_effort": "medium" if upgrade else "low",
        "max_output_tokens": None,
        "temperature": None,
        "send_image": visual,
        "use_visual_decision": visual,
        "context_id": context,
        "subgoal": "",
        "reason": (
            f"context={context}, visual={visual}, "
            f"risky={risky}, upgrade={upgrade}"
        ),
    }
