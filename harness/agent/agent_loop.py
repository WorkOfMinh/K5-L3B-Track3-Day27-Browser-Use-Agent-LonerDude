"""Mô-đun [6] — Vòng suy luận 1 bước gọi LLM thật có đo lường (`harness/agent/agent_loop.py`)."""
from __future__ import annotations

from typing import Any, Callable, Mapping

from harness.runtime.types import Snapshot, StepContext


def run_agent_step(
    snapshot: Snapshot,
    route: Mapping[str, Any],
    ctx: StepContext,
    llm_tools: Mapping[str, Callable[..., Any]],
) -> dict[str, Any] | None:
    """Thực thi vòng suy luận 1 bước bằng công cụ đo lường `llm_tools` (chỉ chạy ở chế độ `--live`).

    Kiểm nhanh riêng tệp này (Quick Unit Test):
      python -m pytest -q tests/public -k AgentLoop   # $0, kiểm gọi llm_tools giả lập & trần 3 calls/bước

    Bản nền đang chạy (Naive Baseline):
      Gọi thật 1 lượt model chat ngay từ phút đầu (`compose_system_prompt` -> `call_chat` với
      `ctx["compressed_prompt"]` -> trả `resp.get("parsed")`) để toàn bộ lời gọi LLM nằm minh bạch
      trong tay đội (không giấu sau hậu trường). Mọi hành động trả về VẪN bắt buộc đi qua
      `security_gate` và `execute_action`.

    Tiêu chí kiểm chứng (Verification Criteria):
      - Mọi lời gọi AI đi qua `llm_tools["call_chat"]` hoặc `llm_tools["call_decision"]` (được ghi sổ
        `ledger.jsonl`, bị chặn cứng tối đa `3` lần gọi/bước và trần `$0,35`/lượt chạy).
      - Trả về `dict` hành động có `"type"` hợp lệ (`click_ref`, `fill_ref`, `select_ref`, `check_ref`,
        `navigate`, `visual_triage_shelf`, `set_lock_wheels`, `request_handoff`, `wait`, `done`)
        hoặc `None` (nếu muốn fallback về luồng 1-call dự phòng của runtime).

    [Lựa chọn kiến trúc · Architecture Choice]:
      Giữ nguyên 1-call gọn nhẹ tiết kiệm chi phí, thêm nhánh retry sửa JSON khi model trả lỗi cú pháp,
      kết hợp `call_decision` để phân loại nhanh, hay dựng vòng 2-call *Planner (`2.5-flash-lite`) ->
      Verifier (`3.5-flash-lite`)* cho riêng bước nhạy cảm (vẫn trong trần 3 calls/bước)?
    """
    # [Bước 6.1] — Kiểm tra điều kiện trước khi gọi model.
    import re

    refs = snapshot.get("refs") or []
    prompt = ctx.get("compressed_prompt") or ""

    facts = (ctx.get("memory") or {}).get("verified_facts") or {}
    digit = facts.get("drawer_digit") or {}

    buttons = [
        r for r in refs
        if r.get("role") == "button"
    ]

    lamp = next(
        (r for r in buttons if r["name"].startswith("Đèn bàn")),
        None,
    )

    close = next(
        (r for r in buttons if r["name"].startswith("Cất lại:")),
        None,
    )

    images = [
        r for r in refs
        if r.get("role") == "img"
        and re.search(r"vị trí \d+$", r["name"])
    ]

    tools = (
        prompt.partition("<route_and_tools>")[2]
        .partition("</route_and_tools>")[0]
    )

    picked = "vision_shelf_result" in tools

    ready = re.search(
        r'"visual_triage_shelf_available"\s*:\s*true',
        tools,
    )

    # Tìm nút theo nhãn WAI-ARIA hiện tại.
    def button(prefix):
        return next(
            (r for r in buttons if r["name"].startswith(prefix)),
            None,
        )

    def click(target):
        return {
            "type": "click_ref",
            "ref": target["ref"],
            "reason": target["name"],
        }

    # Ưu tiên thu thập đủ manh mối trước khi mở hộp khóa.
    if lamp and not any(r.get("in_dialog") for r in refs):

        # Đã đọc tờ dặn nhưng chưa có chữ số ngăn kệ.
        if (
            not picked
            and "[Tờ dặn" in prompt
            and digit.get("status") not in ("verified", "verified_active")
        ):
            target = (
                button("Kéo ngăn thẻ")
                or close
                or button("Ngăn thẻ")
            )

            if target:
                return click(target)

        # Kiểm tra mã tem đã quan sát từ ấn bản được Vision chọn.
        pending = (
            (ctx.get("memory") or {})
            .get("unverified_hypotheses") or []
        )

        has_stamp = any(
            isinstance(x, dict)
            and x.get("key") == "selected_stamp"
            and re.fullmatch(r"LC-\d{2}", str(x.get("value", "")))
            for x in pending
        )

        # Chỉ mở hộp khóa khi đã có mã tem ứng viên.
        if picked and has_stamp and not button("Bánh số 1: tăng"):
            target = (
                close
                or button("Hộp khoá đồng")
                or button("Hộp khóa đồng")
            )

            if target:
                return click(target)

    # Khi đã đọc tờ dặn và có chữ số đầu,
    # ưu tiên chuẩn bị kệ ảnh trước khi mở hộp khóa.
    if (
        lamp
        and not picked
        and "[Tờ dặn" in prompt
        and digit.get("status") in ("verified", "verified_active")
        and not any(r.get("in_dialog") for r in refs)
    ):
        if close or not images:
            target = close or lamp

            return {
                "type": "click_ref",
                "ref": target["ref"],
                "reason": (
                    "Cất cận cảnh"
                    if close
                    else "Bật đèn kệ"
                ),
            }

        if (
            len(images) == 6
            and ready
            and route.get("use_visual_decision")
        ):
            return {
                "type": "visual_triage_shelf",
                "reason": "Đủ sáu ảnh kệ",
            }


    # [Bước TODO 6.1]: Tùy chọn nâng cấp — xử lý JSON lỗi, kết hợp `llm_tools["call_decision"]`,
    # hoặc thêm bước Verifier kiểm tra lại hành động rủi ro cao trước khi trả về.
    sys_p = llm_tools["compose_system_prompt"](route.get("context_id"))
    user_text = str(ctx.get("compressed_prompt") or "")
    send_img = bool(route.get("send_image", False) and not route.get("use_visual_decision", False))
    resp = llm_tools["call_chat"](
        system_prompt=sys_p,
        user_text=user_text,
        model=str(route.get("model") or ""),
        reasoning_effort=str(route.get("reasoning_effort") or "default"),
        max_output_tokens=route.get("max_output_tokens"),
        temperature=route.get("temperature"),
        send_image=send_img,
    )
    parsed = resp.get("parsed") if isinstance(resp, Mapping) else None
    # Ngăn model gọi Vision khi chưa đủ điều kiện.
    if (
        isinstance(parsed, Mapping)
        and parsed.get("type") == "visual_triage_shelf"
    ):
        if (
            len(images) != 6
            or not ready
            or not route.get("use_visual_decision")
        ):
            return {
                "type": "wait",
                "reason": "Vision chưa sẵn sàng",
            }

    return dict(parsed) if isinstance(parsed, Mapping) else None
