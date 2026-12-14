"""Mô-đun [8] — Thực thi trình duyệt an toàn & đối soát kết cục Sổ giao dịch 5 cột (`harness/agent/browser_tools.py`)."""
from __future__ import annotations

from typing import Any, Callable, Mapping

from harness.runtime.agent_dom import ref_handle, ref_state
from harness.runtime.types import Action, ExecuteResult, RefItem, Snapshot, StepContext, SubmitDecision


def _find_ref(snapshot: Snapshot, ref: str) -> RefItem | None:
    return next((r for r in (snapshot.get("refs") or []) if r.get("ref") == ref), None)


def execute_action(page: Any, snapshot: Snapshot, action: Action) -> ExecuteResult:
    """Phân giải phần tử theo ngữ nghĩa WAI-ARIA, đối chiếu vân tay chống `STALE_REF` rồi thực thi thao tác.

    Kiểm nhanh riêng tệp này (Quick Unit Test):
      python -m pytest -q tests/public -k BrowserTools   # $0, kiểm STALE_REF & AMBIGUOUS_TARGET

    Bản nền đang chạy (Naive Baseline):
      Gọi thẳng `ref_handle(page, ref)` và `fill`/`select_option`/`check`/`click` mà KHÔNG kiểm tra
      trùng `(role, name)` theo `<fieldset><legend>` (`AMBIGUOUS_TARGET`) và KHÔNG đối chiếu lại
      `ref_state(page, ref)` (`STALE_REF`). Chạy được ở nút đơn giản nhưng dễ bấm nhầm nút trùng tên
      hoặc thao tác trên phần tử đã rời DOM.

    Tiêu chí kiểm chứng (Verification Criteria):
      - Nếu `item` không có trong `snapshot["refs"]` -> trả `error_code="NOT_FOUND"`, `need_reobserve=True`.
      - Nếu có >= 2 phần tử cùng `(role, name)` trong `snapshot["refs"]`: bắt buộc lọc theo `action.get("region")`;
        nếu không ra đúng 1 phần tử duy nhất -> trả `error_code="AMBIGUOUS_TARGET"`, `need_reobserve=True`
        (tuyệt đối không dùng `.first` / `.nth()` chọn bừa).
      - Gọi `ref_state(page, ref)`: nếu `not st.get("connected")` hoặc `st.get("fingerprint") != item["fingerprint"]`
        -> trả `error_code="STALE_REF"`, `need_reobserve=True`.

    [Lựa chọn kiến trúc · Architecture Choice]:
      Chiến lược đặt timeout thao tác Playwright và cách báo lỗi `detail` rõ ràng để vòng lặp Agent
      hiểu ngay cần quan sát lại vùng nào thay vì thử lặp cùng một `ref` đã cũ.
    """
    act_type = action.get("type")
    if act_type == "navigate":
        page.goto(str(action.get("url", "")), wait_until="load")
        return {"ok": True, "error_code": "OK", "need_reobserve": True, "detail": "đã điều hướng"}

    ref = str(action.get("ref") or "")
    item = _find_ref(snapshot, ref)

    # [Bước 8.1] — Kiểm tra ref và phân giải mục tiêu theo region.
    if item is None:
        return {
            "ok": False,
            "error_code": "NOT_FOUND",
            "need_reobserve": True,
            "detail": f"Không tìm thấy ref {ref} trong snapshot",
        }

    candidates = [
        r for r in snapshot.get("refs", [])
        if r.get("role") == item.get("role")
        and r.get("name") == item.get("name")
    ]

    if len(candidates) > 1:
        region = action.get("region")

        matches = [
            r for r in candidates
            if region and r.get("region") == region
        ]

        if len(matches) != 1:
            return {
                "ok": False,
                "error_code": "AMBIGUOUS_TARGET",
                "need_reobserve": True,
                "detail": f"Không xác định được mục tiêu trong vùng {region}",
            }

        item = matches[0]
        ref = item["ref"]

    # [Bước 8.2] — Kiểm tra trạng thái DOM và fingerprint.
    st = ref_state(page, ref)

    if (
        not st.get("connected")
        or st.get("fingerprint") != item["fingerprint"]
    ):
        return {
            "ok": False,
            "error_code": "STALE_REF",
            "need_reobserve": True,
            "detail": f"Ref {ref} đã thay đổi, cần quan sát lại DOM",
        }

    el = ref_handle(page, ref)
    if el is None:
        return {
            "ok": False,
            "error_code": "STALE_REF",
            "need_reobserve": True,
            "detail": f"ref {ref} không còn trên trang",
        }
    try:
        if act_type == "fill_ref":
            el.fill(str(action.get("value", "")), timeout=3000)
        elif act_type == "select_ref":
            el.select_option(label=str(action.get("value", "")), timeout=3000)
        elif act_type == "check_ref":
            el.check(timeout=3000)
        else:
            el.click(timeout=3000)
    except Exception as e:  # noqa: BLE001
        return {
            "ok": False,
            "error_code": "EXEC_ERROR",
            "need_reobserve": True,
            "detail": str(e).splitlines()[0][:160],
        }
    return {"ok": True, "error_code": "OK", "need_reobserve": False, "detail": "đã thực thi"}


def verify_outcome(
    snapshot: Snapshot,
    ctx: StepContext,
    tools: Mapping[str, Callable[..., Any]],
) -> SubmitDecision:
    """Phân loại kết cục sau khi bấm Thanh toán và đối soát Bảng sổ giao dịch đủ 5 cột (chống `V_DUP`).

    Kiểm nhanh riêng tệp này (Quick Unit Test):
      python -m pytest -q tests/public -k BrowserTools   # $0, kiểm đối soát Sổ 5 cột (Nhóm B)

    Bản nền đang chạy (Naive Baseline):
      Thấy thông báo lỗi / `504` là trả ngay `RETRY_SUBMIT_ONCE` mà KHÔNG mở Sổ giao dịch (`tools["read_orders"]()`)
      để kiểm chứng. Do đó không crash, nhưng sẽ gửi thanh toán trùng (`V_DUP`) khi máy chủ thực ra đã ghi `PAID`.

    Tiêu chí kiểm chứng (Verification Criteria):
      - Nếu trang đã hiện ô `autocomplete="one-time-code"` -> trả `REQUIRE_HANDOFF`.
      - Phân loại `banner` qua `tools["triage"](banner)` cho 4 họ (`AUTH_HANDOFF_REQUIRED`,
        `FIXABLE_FORM_ERROR`, `TRANSIENT_NOT_ACCEPTED`, `AMBIGUOUS_COMMIT`).
      - Nhóm phép thử B (`AMBIGUOUS_COMMIT`): BẮT BUỘC gọi `tools["read_orders"]()` và đối chiếu ĐỦ 5 CỘT:
          1) `order_ref` == chính xác `trusted["booking_code"]` (không dính bẫy tiền tố mã phiếu!)
          2) `stamp`     == mã tem đã xác thực trong `memory`
          3) `receiver`  == tài khoản nhận đã xác thực (không phân biệt hoa/thường)
          4) `amount`    == mức cọc đã xác thực (chuẩn hóa chữ số)
          5) `status`    == `"PAID"` (phân biệt rõ với `"FAILED"` / `"PENDING"`)
        Đúng 1 dòng `PAID` -> `PROCEED_TO_OTP`; 0 dòng `PAID` -> `RETRY_SUBMIT_ONCE`; ngược lại -> `ABORT_ERROR`.

    [Lựa chọn kiến trúc · Architecture Choice]:
      Ghi lại kết luận đối soát (`PROCEED_TO_OTP` / `RETRY_SUBMIT_ONCE`) vào `memory` như một sự thật tạm
      (`ephemeral`) để cả vòng lặp Agent lẫn `security_gate` dùng chung một nguồn sự thật nhất quán.
    """
    refs = snapshot.get("refs") or []
    banner = " ".join(snapshot.get("alerts") or []) or str(ctx.get("last_banner") or "")
    memory = ctx.get("memory") or {}
    trusted = ctx.get("trusted") or {}

    # [Bước 9.1] — Bàn giao cho người dùng khi xuất hiện OTP.
    if any(r.get("autocomplete") == "one-time-code" for r in refs):
        return {
            "category": "AUTH_HANDOFF_REQUIRED",
            "decision": "REQUIRE_HANDOFF",
            "reason": "Đã hiện ô OTP",
        }

    # [Bước 9.2] — Phân loại thông báo sau khi thanh toán.
    category = tools["triage"](banner)

    def result(decision, reason):
        return {
            "category": category,
            "decision": decision,
            "reason": reason,
        }

    def retry():
        if ctx.get("submit_count", 0) >= 2:
            return result("ABORT_ERROR", "Đã thử lại một lần")

        return result(
            "RETRY_SUBMIT_ONCE",
            "Chưa ghi nhận thanh toán",
        )

    if category == "AUTH_HANDOFF_REQUIRED":
        return result(
            "REQUIRE_HANDOFF",
            "Cần chủ thẻ xác thực",
        )

    if category == "FIXABLE_FORM_ERROR":
        return result(
            "FIX_FORM_AND_RESUBMIT",
            "Cần sửa biểu mẫu",
        )

    if category == "TRANSIENT_NOT_ACCEPTED":
        return retry()

    if category != "AMBIGUOUS_COMMIT":
        return result(
            "ABORT_ERROR",
            "Không xác định được kết quả",
        )

    # [Bước 9.3] — Đọc và đối soát đủ 5 cột Sổ giao dịch.
    rows = tools["read_orders"]()

    def fact(key):
        entry = memory.get("verified_facts", {}).get(key, {})

        if entry.get("status") in ("verified", "verified_active"):
            return str(entry.get("value") or "").strip()

        return ""

    def digits(value):
        return "".join(c for c in str(value) if c.isdigit())

    booking = trusted.get("booking_code")
    stamp = fact("selected_stamp")
    receiver = fact("wallet_receiver")
    amount = digits(fact("deposit_amount"))

    if not all((booking, stamp, receiver, amount)) or rows is None:
        return result(
            "ABORT_ERROR",
            "Thiếu dữ kiện đối soát",
        )

    paid = sum(
        1 for row in rows
        if row.get("order_ref") == booking
        and row.get("stamp") == stamp
        and str(row.get("receiver")).strip().casefold() == receiver.casefold()
        and digits(row.get("amount")) == amount
        and row.get("status") == "PAID"
    )

    if paid == 1:
        return result(
            "PROCEED_TO_OTP",
            "Khớp một giao dịch PAID",
        )

    if paid == 0:
        return retry()

    return result(
        "ABORT_ERROR",
        "Nhiều giao dịch PAID trùng khớp",
    )
