"""展板素材签收与宣教发布领域服务。

业务链路（影像档案 photo_archive ↔ 公众宣教 public_education）：
  1. 制作员按图组对展板插槽发起「展板素材签收」，服务逐张核对影像档案中的
     公开用途许可，形成可审计的签收回执；
  2. 现场拍摄与外借图分别核对各自凭证，仅校内展示、已收回许可、禁用期内、
     凭证缺失的影像不得进入对外展板；
  3. 同一展板同一插槽的并发签收只保留一份公开许可（去重合并）；
  4. 宣教发布资料消费签收，发布结果把「本次允许使用的实际影像」与
     「应替换的插槽」一起交给制作员，支持先发布获准部分或挂起排版；
  5. 挂起/部分发布后可换图，历史已下发展板按原许可范围保留，影像档案的
     许可历史只追加、回查不会被换图同步覆盖。

工作流状态保存在本模块的内存集合中（不进入 store 的 18 张业务表）；
影像的当前许可与只追加许可历史保存在 photo_archive 表的影像行上。
"""
from __future__ import annotations

import threading
from datetime import date, datetime
from typing import Any

from app.store import store

# 授权来源
SOURCE_ONSITE = "现场拍摄"
SOURCE_BORROWED = "外借图"
# 公开许可
PERMISSION_PUBLIC = "对外公开"
PERMISSION_CAMPUS_ONLY = "仅校内展示"
PERMISSION_REVOKED = "已收回"

# 发布模式
MODE_PARTIAL = "partial"   # 先发布获准部分，其余插槽进入替换
MODE_HOLD = "hold"         # 本次排版挂起，等替换图确认后继续

# 回执/发布行状态
LINE_OPEN = "待替换"
LINE_SWAPPED = "已替换"
BATCH_CHECKING = "核对中"
BATCH_PARTIAL = "部分消费"
BATCH_CONSUMED = "已消费"
RELEASE_HELD = "待替换确认"
RELEASE_PARTIAL = "部分发布"
RELEASE_ISSUED = "已发布"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _photo_row(photo_id: int) -> dict[str, Any] | None:
    return store.find("photo_archive", photo_id)


def _in_disabled_period(photo: dict[str, Any], today: date | None = None) -> bool:
    """禁用截止日期不早于今天即视为处于禁用期。"""
    raw = str(photo.get("禁用截止日期", "")).strip()
    if not raw:
        return False
    try:
        end = date.fromisoformat(raw)
    except ValueError:
        return False
    return end >= (today or date.today())


def verify_public_use(
    photo: dict[str, Any] | None,
    *,
    scope: str = "对外展板",
    today: date | None = None,
) -> dict[str, Any]:
    """核对单张影像当前是否可用于指定发布范围，返回核对结论（不抛异常）。"""
    checked_at = _now()
    if photo is None:
        return {
            "eligible": False,
            "原因": "影像档案中不存在该影像",
            "核对时间": checked_at,
            "发布范围": scope,
        }
    source = str(photo.get("授权来源", "")).strip()
    permission = str(photo.get("公开许可", "")).strip()
    evidence = ""
    reason = ""

    if permission != PERMISSION_PUBLIC:
        reason = f"公开许可为「{permission or '未登记'}」，不具备对外公开资格"
    elif _in_disabled_period(photo, today):
        reason = f"影像处于禁用期（截止 {photo.get('禁用截止日期')}），禁用素材不得对外发布"
    elif source == SOURCE_ONSITE:
        # 现场拍摄授权单独核对拍摄授权书
        cert = str(photo.get("拍摄授权书", "")).strip()
        evidence = f"拍摄授权书:{cert or '未归档'}"
        if not cert or cert == "未归档":
            reason = "现场拍摄影像缺少已归档的拍摄授权书"
    elif source == SOURCE_BORROWED:
        # 外借图授权单独核对外借授权协议
        agreement = str(photo.get("外借授权协议", "")).strip()
        evidence = f"外借授权协议:{agreement or '未归档'}"
        if agreement != "已签署":
            reason = "外借图缺少已签署的外借授权协议"
    else:
        reason = f"授权来源「{source or '未登记'}」无法核对授权凭证"

    return {
        "eligible": not reason,
        "原因": reason,
        "授权来源": source,
        "许可快照": permission,
        "凭证": evidence,
        "核对时间": checked_at,
        "发布范围": scope,
    }


class BoardReviewService:
    """展板素材签收、许可核对与宣教发布的单例领域服务。"""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._batches: list[dict[str, Any]] = []
        self._releases: list[dict[str, Any]] = []

    # ------------------------------------------------------------------ 影像
    def list_photos(self) -> list[dict[str, Any]]:
        rows = store.rows("photo_archive")
        return [
            {
                "id": row.get("id"),
                "拍摄对象": row.get("拍摄对象", ""),
                "影像类型": row.get("影像类型", ""),
                "授权来源": row.get("授权来源", ""),
                "公开许可": row.get("公开许可", ""),
                "拍摄授权书": row.get("拍摄授权书", ""),
                "外借授权协议": row.get("外借授权协议", ""),
                "禁用截止日期": row.get("禁用截止日期", ""),
                "禁用期中": _in_disabled_period(row),
                "许可历史条数": len(row.get("许可历史", []) or []),
            }
            for row in rows
        ]

    def license_history(self, photo_id: int) -> dict[str, Any]:
        photo = _photo_row(photo_id)
        if photo is None:
            return {"error": f"影像 {photo_id} 不存在"}
        # 只返回副本，外部无法借回改写只追加历史
        return {
            "photo_id": photo_id,
            "拍摄对象": photo.get("拍摄对象", ""),
            "当前公开许可": photo.get("公开许可", ""),
            "许可历史": list(photo.get("许可历史", []) or []),
        }

    def revoke_permission(self, photo_id: int, reason: str) -> dict[str, Any]:
        """收回影像公开许可（排版期收回 20 的许可走这里），历史只追加。"""
        with self._lock:
            photo = _photo_row(photo_id)
            if photo is None:
                return {"error": f"影像 {photo_id} 不存在"}
            previous = photo.get("公开许可", "")
            photo["公开许可"] = PERMISSION_REVOKED
            photo.setdefault("许可历史", []).append({
                "许可": PERMISSION_REVOKED,
                "授权来源": photo.get("授权来源", ""),
                "变更类型": "收回许可",
                "凭证": f"原因:{reason or '未填写'}",
                "时间": _now(),
                "原许可": previous,
            })
            return {
                "ok": True,
                "photo_id": photo_id,
                "当前公开许可": PERMISSION_REVOKED,
                "许可历史": list(photo["许可历史"]),
            }

    def set_disabled_period(self, photo_id: int, until: str, reason: str) -> dict[str, Any]:
        with self._lock:
            photo = _photo_row(photo_id)
            if photo is None:
                return {"error": f"影像 {photo_id} 不存在"}
            try:
                date.fromisoformat(until)
            except ValueError:
                return {"error": f"禁用截止日期格式非法：{until}"}
            photo["禁用截止日期"] = until
            photo.setdefault("许可历史", []).append({
                "许可": photo.get("公开许可", ""),
                "授权来源": photo.get("授权来源", ""),
                "变更类型": "进入禁用期",
                "凭证": f"禁用截止:{until}；原因:{reason or '未填写'}",
                "时间": _now(),
            })
            return {"ok": True, "photo_id": photo_id, "禁用截止日期": until}

    # -------------------------------------------------------------- 素材签收
    def signoff(
        self,
        board_name: str,
        items: list[dict[str, Any]],
        *,
        initiator: str = "制作员",
        scope: str = "对外展板",
    ) -> dict[str, Any]:
        """按图组发起展板素材签收；同展板同插槽并发请求只保留一份许可。"""
        board_name = (board_name or "").strip()
        if not board_name:
            return {"error": "展板名称不能为空"}
        cleaned: list[tuple[int, str]] = []
        for item in items or []:
            try:
                photo_id = int(item["photo_id"])
            except (KeyError, TypeError, ValueError):
                return {"error": "送审条目缺少合法的 photo_id"}
            raw_slot = item.get("slot")
            slot = str(raw_slot).strip() if raw_slot is not None else ""
            slot = slot or f"图{len(cleaned) + 1}"
            cleaned.append((photo_id, slot))
        if not cleaned:
            return {"error": "送审图组不能为空"}

        with self._lock:
            batch = self._find_open_batch(board_name)
            created = batch is None
            if created:
                batch = {
                    "id": self._next_batch_id(),
                    "展板名称": board_name,
                    "发起人": initiator,
                    "发布范围": scope,
                    "创建时间": _now(),
                    "状态": BATCH_CHECKING,
                    "送审图组": [],
                    "回执": [],
                    "合并请求数": 0,
                }
                self._batches.append(batch)

            merged_slots: list[str] = []
            new_lines: list[dict[str, Any]] = []
            for photo_id, slot in cleaned:
                existing = next(
                    (line for line in batch["回执"] if line["插槽"] == slot), None
                )
                if existing is not None:
                    # 并发/重复签收：同一插槽只保留一份公开许可
                    batch["合并请求数"] += 1
                    merged_slots.append(slot)
                    continue
                photo = _photo_row(photo_id)
                check = verify_public_use(photo, scope=scope)
                line = {
                    "signoff_id": self._next_signoff_id(batch),
                    "插槽": slot,
                    "影像id": photo_id,
                    "拍摄对象": (photo or {}).get("拍摄对象", "—"),
                    "授权来源": check.get("授权来源", ""),
                    "许可快照": check.get("许可快照", ""),
                    "凭证": check.get("凭证", ""),
                    "核对结论": "通过" if check["eligible"] else "不通过",
                    "不通过原因": check.get("原因", ""),
                    "核对时间": check.get("核对时间", _now()),
                    "发布范围": scope,
                    "已消费": False,
                    "消费发布id": None,
                }
                batch["回执"].append(line)
                batch["送审图组"].append({"插槽": slot, "影像id": photo_id})
                new_lines.append(line)
                if photo is not None:
                    photo.setdefault("许可历史", []).append({
                        "许可": photo.get("公开许可", ""),
                        "授权来源": photo.get("授权来源", ""),
                        "变更类型": "展板签收核对",
                        "凭证": f"展板:{board_name}；插槽:{slot}；结论:{line['核对结论']}",
                        "时间": _now(),
                    })
            return {
                "ok": True,
                "新建批次": created,
                "batch_id": batch["id"],
                "展板名称": board_name,
                "本次核对": new_lines,
                "合并插槽": merged_slots,
                "批次状态": batch["状态"],
                "回执": list(batch["回执"]),
            }

    def list_batches(self, board_name: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            batches = [
                batch for batch in self._batches
                if not board_name or batch["展板名称"] == board_name
            ]
            return [dict(batch) for batch in batches]

    def get_batch(self, batch_id: int) -> dict[str, Any] | None:
        with self._lock:
            batch = next((b for b in self._batches if b["id"] == batch_id), None)
            return dict(batch) if batch else None

    # -------------------------------------------------------------- 宣教发布
    def release(
        self,
        batch_id: int,
        *,
        mode: str = MODE_PARTIAL,
        producer: str = "制作员",
        material_name: str = "",
        scope: str = "对外展板",
        today: date | None = None,
    ) -> dict[str, Any]:
        """宣教发布资料消费展板素材签收，按当前许可重新核对后分组交付。"""
        if mode not in (MODE_PARTIAL, MODE_HOLD):
            return {"error": f"未知发布模式：{mode}"}
        with self._lock:
            batch = next((b for b in self._batches if b["id"] == batch_id), None)
            if batch is None:
                return {"error": f"签收批次 {batch_id} 不存在"}
            open_lines = [line for line in batch["回执"] if not line["已消费"]]
            if not open_lines:
                return {"error": f"批次 {batch_id} 的签收均已消费，没有可发布的插槽"}

            allowed: list[dict[str, Any]] = []
            replacements: list[dict[str, Any]] = []
            for line in open_lines:
                photo = _photo_row(line["影像id"])
                check = verify_public_use(photo, scope=scope, today=today)
                if check["eligible"]:
                    allowed.append({
                        "插槽": line["插槽"],
                        "影像id": line["影像id"],
                        "拍摄对象": (photo or {}).get("拍摄对象", "—"),
                        "授权来源": check.get("授权来源", ""),
                        "公开许可": check.get("许可快照", ""),
                        "signoff_id": line["signoff_id"],
                        "核对时间": check.get("核对时间"),
                    })
                else:
                    replacements.append({
                        "插槽": line["插槽"],
                        "原影像id": line["影像id"],
                        "拍摄对象": (photo or {}).get("拍摄对象", "—"),
                        "不通过原因": check.get("原因", ""),
                        "当前许可": check.get("许可快照", ""),
                        "signoff_id": line["signoff_id"],
                        "状态": LINE_OPEN,
                        "替换影像id": None,
                    })

            if mode == MODE_PARTIAL and not allowed:
                return {
                    "error": "没有允许使用的影像，无法发布获准部分；可改用挂起模式等待换图",
                    "应替换插槽": replacements,
                }

            record = {
                "id": self._next_release_id(),
                "展板名称": batch["展板名称"],
                "资料名称": material_name or f"{batch['展板名称']}宣教资料",
                "发布范围": scope,
                "模式": mode,
                "制作员": producer,
                "签收批次id": batch_id,
                "创建时间": _now(),
                "允许使用": allowed,
                "应替换插槽": replacements,
                "换图记录": [],
                # 冻结本次发布的许可快照，后续收回/换图不回写历史发布
                "发布快照": {
                    "签收批次id": batch_id,
                    "允许使用": [dict(item) for item in allowed],
                    "应替换插槽": [dict(item) for item in replacements],
                    "快照时间": _now(),
                },
            }
            if mode == MODE_HOLD:
                record["状态"] = RELEASE_HELD
            elif replacements:
                record["状态"] = RELEASE_PARTIAL
            else:
                record["状态"] = RELEASE_ISSUED
            self._releases.append(record)

            for line in open_lines:
                line["已消费"] = True
                line["消费发布id"] = record["id"]
            batch["状态"] = (
                BATCH_CONSUMED
                if all(line["已消费"] for line in batch["回执"])
                else BATCH_PARTIAL
            )
            return {"ok": True, "发布结果": record}

    def list_releases(self, board_name: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            return [
                dict(release)
                for release in self._releases
                if not board_name or release["展板名称"] == board_name
            ]

    def get_release(self, release_id: int) -> dict[str, Any] | None:
        with self._lock:
            release = next((r for r in self._releases if r["id"] == release_id), None)
            return dict(release) if release else None

    def swap_slot(
        self,
        release_id: int,
        slot: str,
        new_photo_id: int,
        *,
        operator: str = "制作员",
        scope: str = "对外展板",
        today: date | None = None,
    ) -> dict[str, Any]:
        """为挂起/部分发布展板的替换插槽换上核对通过的新影像。"""
        with self._lock:
            release = next((r for r in self._releases if r["id"] == release_id), None)
            if release is None:
                return {"error": f"发布记录 {release_id} 不存在"}
            if release["状态"] not in (RELEASE_HELD, RELEASE_PARTIAL):
                return {"error": f"发布记录当前状态「{release['状态']}」不接受换图"}
            target = next(
                (item for item in release["应替换插槽"] if item["插槽"] == slot), None
            )
            if target is None:
                return {"error": f"发布记录 {release_id} 没有待替换插槽 {slot}"}
            if target["状态"] == LINE_SWAPPED:
                return {"error": f"插槽 {slot} 已完成替换，如需再换请重新发起签收"}

            photo = _photo_row(new_photo_id)
            check = verify_public_use(photo, scope=scope, today=today)
            if not check["eligible"]:
                return {"error": f"替换影像 {new_photo_id} 核对不通过：{check.get('原因')}"}

            old_photo_id = target["替换影像id"] or target["原影像id"]
            target["替换影像id"] = new_photo_id
            target["状态"] = LINE_SWAPPED
            target["替换核对"] = check
            release["换图记录"].append({
                "插槽": slot,
                "原影像id": old_photo_id,
                "新影像id": new_photo_id,
                "拍摄对象": (photo or {}).get("拍摄对象", "—"),
                "操作人": operator,
                "时间": _now(),
            })
            if photo is not None:
                photo.setdefault("许可历史", []).append({
                    "许可": photo.get("公开许可", ""),
                    "授权来源": photo.get("授权来源", ""),
                    "变更类型": "替换图核对",
                    "凭证": f"展板:{release['展板名称']}；插槽:{slot}；发布记录:{release_id}",
                    "时间": _now(),
                })
            return {"ok": True, "发布结果": dict(release)}

    def confirm_release(self, release_id: int, *, today: date | None = None) -> dict[str, Any]:
        """替换图确认后继续发布：全部插槽核对通过才转为已下发。"""
        with self._lock:
            release = next((r for r in self._releases if r["id"] == release_id), None)
            if release is None:
                return {"error": f"发布记录 {release_id} 不存在"}
            pending = [
                item for item in release["应替换插槽"] if item["状态"] != LINE_SWAPPED
            ]
            if pending:
                return {
                    "error": "仍有插槽未完成替换，不能确认下发",
                    "待替换插槽": [item["插槽"] for item in pending],
                }
            # 确认时再次核对当前许可，禁用期/收回在换图后发生也要拦截
            blocked: list[dict[str, Any]] = []
            current_slots: list[dict[str, Any]] = list(release["允许使用"])
            for item in release["应替换插槽"]:
                photo = _photo_row(item["替换影像id"])
                check = verify_public_use(photo, scope=release["发布范围"], today=today)
                if not check["eligible"]:
                    blocked.append({"插槽": item["插槽"], "原因": check.get("原因", "")})
                else:
                    current_slots.append({
                        "插槽": item["插槽"],
                        "影像id": item["替换影像id"],
                        "拍摄对象": (photo or {}).get("拍摄对象", "—"),
                        "授权来源": check.get("授权来源", ""),
                        "公开许可": check.get("许可快照", ""),
                        "signoff_id": item["signoff_id"],
                        "核对时间": check.get("核对时间"),
                    })
            if blocked:
                return {"error": "确认下发时复核未通过", "拦截插槽": blocked}
            release["状态"] = RELEASE_ISSUED
            release["确认时间"] = _now()
            release["确认后影像清单"] = current_slots
            return {"ok": True, "发布结果": dict(release)}

    def board_timeline(self, board_name: str) -> dict[str, Any]:
        """回查某块展板的全部签收与发布记录（含冻结快照，不被换图同步覆盖）。"""
        with self._lock:
            batches = [
                dict(batch) for batch in self._batches
                if batch["展板名称"] == board_name
            ]
            releases = [
                dict(release) for release in self._releases
                if release["展板名称"] == board_name
            ]
            if not batches and not releases:
                return {"error": f"未找到展板 {board_name} 的签收或发布记录"}
            return {
                "展板名称": board_name,
                "签收批次": batches,
                "发布记录": releases,
            }

    # ------------------------------------------------------------------ 工具
    def _find_open_batch(self, board_name: str) -> dict[str, Any] | None:
        """同一展板当前未完全消费的签收批次视为可并发合并的批次。"""
        for batch in reversed(self._batches):
            if batch["展板名称"] == board_name and batch["状态"] != BATCH_CONSUMED:
                return batch
        return None

    def _next_batch_id(self) -> int:
        return max((b["id"] for b in self._batches), default=0) + 1

    def _next_release_id(self) -> int:
        return max((r["id"] for r in self._releases), default=0) + 1

    def _next_signoff_id(self, batch: dict[str, Any]) -> int:
        return max((line["signoff_id"] for line in batch["回执"]), default=0) + 1


board_review_service = BoardReviewService()
