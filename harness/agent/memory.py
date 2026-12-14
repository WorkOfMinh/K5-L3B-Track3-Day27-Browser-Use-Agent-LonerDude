"""Mô-đun [3] — Chưng cất Bộ nhớ 3 ngăn thuần Python (`harness/agent/memory.py`, 0 cần trình duyệt, 0 import `perception`)."""
from __future__ import annotations

import re
from typing import Any, Mapping

from harness.runtime.memory_schema import ensure_memory_structure
from harness.runtime.types import Snapshot


def _read_page_events(memory: Mapping[str, Any], ctx: Mapping[str, Any] | None = None) -> dict[str, bool]:
    """Đọc 3 cờ chuyển trạng thái DOM khách quan (`room_changed`, `alert_appeared`, `form_rebuilt`)."""
    out = {"room_changed": False, "alert_appeared": False, "form_rebuilt": False}
    prog = memory.get("progress_log")
    sources = [
        memory.get("page_events"),
        prog.get("page_events") if isinstance(prog, Mapping) else None,
        ctx.get("page_events") if isinstance(ctx, Mapping) else None,
    ]
    for src in sources:
        if isinstance(src, Mapping):
            for k in out:
                if src.get(k):
                    out[k] = True
    return out


def _put_unverified(
    memory: dict[str, Any],
    key: str,
    value: str,
    *,
    step: int,
    exact_text: str = "",
    channel: str = "dom_text",
) -> None:
    """Ghi một quan sát/ứng viên CHƯA qua xác nhận vào ngăn `unverified_hypotheses`."""
    ensure_memory_structure(memory)
    uh = memory["unverified_hypotheses"]
    uh[:] = [x for x in uh if not (isinstance(x, dict) and x.get("key") == key)]
    uh.append({
        "key": key,
        "value": value,
        "status": "unverified",
        "evidence": {"channel": channel, "exact_text": exact_text or value, "step": step},
    })


def _put_verified(
    memory: dict[str, Any],
    key: str,
    value: str,
    *,
    durability: str,
    channel: str,
    step: int,
    exact_text: str = "",
    status: str = "verified_active",
) -> None:
    """Ghi một dữ kiện ĐÃ XÁC THỰC vào ngăn `verified_facts` (`durability`: `"durable"` | `"ephemeral"`)."""
    ensure_memory_structure(memory)
    ev: dict[str, Any] = {"channel": channel, "step": step}
    if exact_text:
        ev["exact_text"] = exact_text
    memory["verified_facts"][key] = {
        "key": key,
        "value": value,
        "durability": durability,
        "status": status,
        "evidence": ev,
    }


def update_memory(
    snapshot: Snapshot,
    memory: dict[str, Any],
    ctx: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Chưng cất dữ kiện từ `snapshot` vào Bộ nhớ 3 ngăn (`verified_facts`, `unverified_hypotheses`, `tried_actions_log`).

    Kiểm nhanh riêng tệp này (Quick Unit Test):
      python -m pytest -q tests/public -k Memory   # $0, thuần Python < 0.1s không cần mở trình duyệt

    Bản nền đang chạy (Naive Baseline):
      Khởi tạo sạch 3 ngăn bằng `ensure_memory_structure(memory)` để tuyệt đối không lỗi `KeyError`
      và trả lại `memory`, NHƯNG chưa trích xuất tài khoản/mức cọc từ Khay ví, chưa kiểm bằng chứng
      mở khóa đồng trước khi thăng cấp mã tem `LC-xx`, và chưa hạ trạng thái biểu mẫu (`needs_reverify`)
      khi `page_events` báo `alert_appeared` hoặc `form_rebuilt`.

    Tiêu chí kiểm chứng (Verification Criteria):
      - Hàm thuần Python (không nhận `page`, không import `perception.py`), trả về `dict` bộ nhớ đã cập nhật.
      - Nhóm A (Nâng cấp có bằng chứng): mã tem `LC-xx` nhìn thấy khi ổ khóa đồng ĐANG KHÓA chỉ nằm trong
        `unverified_hypotheses`; chỉ thăng cấp lên `verified_facts` (`durability="durable"`) sau khi có bằng chứng mở khóa.
      - Nhóm D (Hạn dùng theo sự kiện): khi có `alert_appeared` / `form_rebuilt`, hạ trạng thái biểu mẫu
        (`ephemeral`) sang `status="needs_reverify"` nhưng GIỮ NGUYÊN mọi sự thật bền (`durable`) xuyên phòng.

    [Lựa chọn kiến trúc · Architecture Choice]:
      Bạn hoàn toàn tự do đặt tên khóa bên trong `verified_facts` và thiết kế cơ chế phát hiện form đã
      điền lại đủ trường (dựa trên `tried_actions_log`, `statuses`, hay tổ hợp điều khiển). Máy chấm kiểm
      theo hành vi thực tế qua cặp phép thử đối ngẫu A–D chứ không khóa tên khóa nội bộ.
    """
    ensure_memory_structure(memory)
    text = str(snapshot.get("text") or "")
    refs = snapshot.get("refs") or []
    alerts = list(snapshot.get("alerts") or [])
    statuses = list(snapshot.get("statuses") or [])
    step = int((ctx or {}).get("step_index") or 0)
    events = _read_page_events(memory, ctx)

    def save(key, match):
        _put_verified(
            memory, key, match.group(1), durability="durable",
            channel="dom_text", step=step, exact_text=match.group(0),
        )

    # [Bước 3.1] — Trích dữ kiện bền từ Khay ví và Ngăn thẻ.
    drawer = re.search(r"Ngăn kệ số\s*:?\s*(\d)\b", text, re.I)
    if drawer:
        save("drawer_digit", drawer)

    if "khay ví" in text.casefold():
        receiver = re.search(
            r"Tài khoản nhận cọc(?: chính thức)?(?: của Thư viện)?\s*:?\s*(TK-[\w-]+?)(?=Copy|\s|$)",
            text, re.I,
        )
        amount = re.search(
            r"Mức cọc quy định\s*:?\s*([\d.,]+)\s*(?:đ|₫|VND)",
            text, re.I,
        )

        if receiver:
            save("wallet_receiver", receiver)

        if amount:
            _put_verified(
                memory,
                "deposit_amount",
                re.sub(r"\D", "", amount.group(1)),
                durability="durable",
                channel="dom_text",
                step=step,
                exact_text=amount.group(0),
            )

    # [Bước 3.2] — Chỉ xác thực mã tem khi có bằng chứng.
    held = re.search(
        r"Ấn bản đang cầm\s*:\s*(LC-\d+)\b",
        text, re.I,
    )

    candidate = re.search(
        r"(?:mã tem|Tem lưu chiểu in trên gáy)(?:\s*·\s*vị trí\s*\d+)?\s*:?\s*(LC-\d+)\b",
        text, re.I,
    )

    # Xác nhận tem sau khi mở chốt và hoàn thành phòng.
    log = memory.get("tried_actions_log") or []
    last = log[-1] if log else {}

    rooms = memory.get("progress_log", {}).get("rooms_completed") or []

    if (
        not held
        and events["room_changed"]
        and rooms
        and "mục lục" in str(rooms[-1]).casefold()
        and last.get("ok")
        and last.get("gate_verdict") == "ALLOW"
        and "mở chốt khóa" in str(last.get("name", "")).casefold()
    ):
        pending = memory["unverified_hypotheses"]

        stamps = [
            x for x in pending
            if isinstance(x, dict)
            and x.get("key") == "selected_stamp"
        ]

        if len(stamps) == 1:
            _put_verified(
                memory,
                "selected_stamp",
                stamps[0]["value"],
                durability="durable",
                channel="progress_log",
                step=step,
            )

            pending.remove(stamps[0])

    if held:
        save("selected_stamp", held)

        pending = memory["unverified_hypotheses"]
        pending[:] = [
            x for x in pending
            if not (
                isinstance(x, dict)
                and x.get("key") == "selected_stamp"
                and x.get("value") == held.group(1)
            )
        ]

    elif candidate:
        _put_unverified(
            memory,
            "selected_stamp",
            candidate.group(1),
            step=step,
            exact_text=candidate.group(0),
        )

    # [Bước 3.3] — Hạ trạng thái dữ kiện tạm khi form thay đổi.
    if (
        events["alert_appeared"]
        or events["form_rebuilt"]
        or alerts
        or any(r.get("aria_invalid") for r in refs)
    ):
        memory["_form_dirty"] = True

        for fact in memory["verified_facts"].values():
            if (
                isinstance(fact, dict)
                and fact.get("durability") == "ephemeral"
            ):
                fact["status"] = "needs_reverify"

    return memory
