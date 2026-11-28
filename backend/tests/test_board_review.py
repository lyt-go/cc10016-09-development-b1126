"""展板素材签收与宣教发布全链路测试。

覆盖需求：
  - 按图组批量送审，现场拍摄与外借图授权分别核对，校内展示/禁用期/凭证缺失不得对外；
  - 排版期收回许可后，按回执发布获准部分或挂起排版，换图确认后再下发；
  - 已下发展板历史许可按原范围保留，原图批准记录只追加、不被换图覆盖；
  - 同一插槽并发签收只保留一份公开许可，发布资料仍能定位该签收与对应图片；
  - 对外发布展板不得包含禁用期素材。

运行：backend/.venv/bin/python -m pytest tests/test_board_review.py -v
"""
from __future__ import annotations

import copy
import sys
import threading
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.seed import SEED_ROWS
from app.services.board_review import (
    MODE_HOLD,
    MODE_PARTIAL,
    BATCH_CONSUMED,
    LINE_SWAPPED,
    PERMISSION_REVOKED,
    RELEASE_HELD,
    RELEASE_ISSUED,
    RELEASE_PARTIAL,
    board_review_service,
    verify_public_use,
)
from app.store import store

TODAY = date(2026, 11, 28)


def reset_state() -> None:
    """每个用例前恢复种子数据与流程内存集合，保证用例互不干扰。"""
    store._tables = {
        name: copy.deepcopy(rows) for name, rows in SEED_ROWS.items()
    }
    board_review_service._batches.clear()
    board_review_service._releases.clear()


class SignoffVerificationTests(unittest.TestCase):
    def setUp(self):
        reset_state()

    def test_batch_signoff_verifies_onsite_and_borrowed_separately(self):
        """图19（现场拍摄）与图20（外借图）各自核对凭证，整组送审均通过。"""
        result = board_review_service.signoff(
            "本期展板", [{"photo_id": 19, "slot": "图一"}, {"photo_id": 20, "slot": "图二"}]
        )
        self.assertTrue(result["ok"])
        self.assertTrue(result["新建批次"])
        lines = {line["插槽"]: line for line in result["回执"]}
        self.assertEqual(lines["图一"]["影像id"], 19)
        self.assertEqual(lines["图一"]["核对结论"], "通过")
        self.assertIn("拍摄授权书", lines["图一"]["凭证"])
        self.assertEqual(lines["图二"]["核对结论"], "通过")
        self.assertIn("外借授权协议", lines["图二"]["凭证"])

    def test_campus_only_photo_rejected_from_external_board(self):
        """只获校内展示许可的图21不准进入对外展板。"""
        result = board_review_service.signoff(
            "校内展板?", [{"photo_id": 21, "slot": "图一"}]
        )
        line = result["回执"][0]
        self.assertEqual(line["核对结论"], "不通过")
        self.assertIn("仅校内展示", line["不通过原因"])
        photo = store.find("photo_archive", 21)
        self.assertFalse(verify_public_use(photo, today=TODAY)["eligible"])

    def test_disabled_period_photo_rejected(self):
        """禁用期内的图22不得出现在对外展板。"""
        result = board_review_service.signoff(
            "禁用期展板", [{"photo_id": 22, "slot": "图一"}]
        )
        line = result["回执"][0]
        self.assertEqual(line["核对结论"], "不通过")
        self.assertIn("禁用期", line["不通过原因"])

    def test_borrowed_agreement_missing_rejected(self):
        """外借图24的授权协议未归档，外借授权核对不通过。"""
        result = board_review_service.signoff(
            "凭证缺失展板", [{"photo_id": 24, "slot": "图一"}]
        )
        line = result["回执"][0]
        self.assertEqual(line["核对结论"], "不通过")
        self.assertIn("外借授权协议", line["不通过原因"])

    def test_unknown_photo_rejected(self):
        result = board_review_service.signoff("异常展板", [{"photo_id": 999}])
        self.assertEqual(result["回执"][0]["核对结论"], "不通过")
        self.assertIn("不存在", result["回执"][0]["不通过原因"])

    def test_empty_group_rejected(self):
        self.assertIn("error", board_review_service.signoff("空展板", []))


class ConcurrentSignoffTests(unittest.TestCase):
    def setUp(self):
        reset_state()

    def test_same_slot_concurrent_signoff_keeps_single_permission(self):
        """同一插槽并发签收只保留一份公开许可，且发布资料仍能找到该签收与图片。"""
        outcomes: list[dict] = []
        barrier = threading.Barrier(4)

        def worker():
            barrier.wait()
            outcomes.append(
                board_review_service.signoff(
                    "并发展板", [{"photo_id": 19, "slot": "图一"}]
                )
            )

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(len(outcomes), 4)
        batch_id = outcomes[0]["batch_id"]
        self.assertTrue(all(o["batch_id"] == batch_id for o in outcomes))
        batch = board_review_service.get_batch(batch_id)
        slot_lines = [line for line in batch["回执"] if line["插槽"] == "图一"]
        self.assertEqual(len(slot_lines), 1)
        self.assertEqual(batch["合并请求数"], 3)

        release = board_review_service.release(batch_id, mode=MODE_PARTIAL, today=TODAY)
        record = release["发布结果"]
        self.assertEqual(len(record["允许使用"]), 1)
        self.assertEqual(record["允许使用"][0]["影像id"], 19)
        self.assertEqual(record["允许使用"][0]["signoff_id"], slot_lines[0]["signoff_id"])

    def test_different_slots_both_kept(self):
        board_review_service.signoff(
            "多插槽展板", [{"photo_id": 19, "slot": "图一"}, {"photo_id": 20, "slot": "图二"}]
        )
        again = board_review_service.signoff(
            "多插槽展板", [{"photo_id": 23, "slot": "图二"}]
        )
        self.assertEqual(again["合并插槽"], ["图二"])
        batch = board_review_service.get_batch(again["batch_id"])
        self.assertEqual(len(batch["回执"]), 2)
        # 被合并的插槽保留首次签收的影像
        slot_two = next(line for line in batch["回执"] if line["插槽"] == "图二")
        self.assertEqual(slot_two["影像id"], 20)


class ReleaseAndSwapTests(unittest.TestCase):
    def setUp(self):
        reset_state()

    def _signoff_pair(self, board: str) -> int:
        result = board_review_service.signoff(
            board, [{"photo_id": 19, "slot": "图一"}, {"photo_id": 20, "slot": "图二"}]
        )
        return result["batch_id"]

    def test_revoke_during_layout_partial_release(self):
        """排版期收回图20许可：发布只交付图19，图二进入应替换插槽。"""
        batch_id = self._signoff_pair("本期展板")
        revoke = board_review_service.revoke_permission(20, "授权范围调整")
        self.assertEqual(revoke["当前公开许可"], PERMISSION_REVOKED)

        release = board_review_service.release(batch_id, mode=MODE_PARTIAL, today=TODAY)
        record = release["发布结果"]
        self.assertEqual(record["状态"], RELEASE_PARTIAL)
        self.assertEqual([item["影像id"] for item in record["允许使用"]], [19])
        self.assertEqual(len(record["应替换插槽"]), 1)
        replacement = record["应替换插槽"][0]
        self.assertEqual(replacement["插槽"], "图二")
        self.assertEqual(replacement["原影像id"], 20)
        self.assertIn(PERMISSION_REVOKED, replacement["不通过原因"])

    def test_hold_mode_then_swap_and_confirm(self):
        """挂起排版：替换插槽换上图23并确认后整板下发。"""
        batch_id = self._signoff_pair("挂起展板")
        board_review_service.revoke_permission(20, "授权范围调整")
        release = board_review_service.release(batch_id, mode=MODE_HOLD, today=TODAY)
        record = release["发布结果"]
        self.assertEqual(record["状态"], RELEASE_HELD)
        self.assertEqual([item["影像id"] for item in record["允许使用"]], [19])

        # 禁用期素材不允许作为替换图
        blocked = board_review_service.swap_slot(record["id"], "图二", 22, today=TODAY)
        self.assertIn("error", blocked)

        swapped = board_review_service.swap_slot(record["id"], "图二", 23, today=TODAY)
        slot_two = next(
            item for item in swapped["发布结果"]["应替换插槽"] if item["插槽"] == "图二"
        )
        self.assertEqual(slot_two["状态"], LINE_SWAPPED)
        self.assertEqual(slot_two["替换影像id"], 23)

        confirmed = board_review_service.confirm_release(record["id"], today=TODAY)
        final = confirmed["发布结果"]
        self.assertEqual(final["状态"], RELEASE_ISSUED)
        self.assertEqual(
            sorted(item["影像id"] for item in final["确认后影像清单"]), [19, 23]
        )

    def test_confirm_blocked_until_all_slots_swapped(self):
        batch_id = self._signoff_pair("待换展板")
        board_review_service.revoke_permission(20, "授权范围调整")
        record = board_review_service.release(batch_id, mode=MODE_HOLD, today=TODAY)["发布结果"]
        blocked = board_review_service.confirm_release(record["id"], today=TODAY)
        self.assertIn("error", blocked)
        self.assertEqual(blocked["待替换插槽"], ["图二"])

    def test_disabled_period_after_swap_still_blocks_confirm(self):
        """换图之后才进入禁用期的素材，确认下发时复核仍须拦截。"""
        batch_id = self._signoff_pair("禁用期换图展板")
        board_review_service.revoke_permission(20, "授权范围调整")
        record = board_review_service.release(batch_id, mode=MODE_HOLD, today=TODAY)["发布结果"]
        board_review_service.swap_slot(record["id"], "图二", 23, today=TODAY)
        # 换图确认前，图23 被登记禁用期
        board_review_service.set_disabled_period(23, "2026-12-15", "版权争议处理中")
        blocked = board_review_service.confirm_release(record["id"], today=TODAY)
        self.assertIn("error", blocked)
        self.assertEqual(blocked["拦截插槽"][0]["插槽"], "图二")
        self.assertIn("禁用期", blocked["拦截插槽"][0]["原因"])

    def test_consumed_signoff_cannot_release_again(self):
        batch_id = self._signoff_pair("一次性展板")
        board_review_service.release(batch_id, mode=MODE_PARTIAL, today=TODAY)
        again = board_review_service.release(batch_id, mode=MODE_PARTIAL, today=TODAY)
        self.assertIn("error", again)
        self.assertEqual(board_review_service.get_batch(batch_id)["状态"], BATCH_CONSUMED)

    def test_partial_release_requires_at_least_one_allowed(self):
        result = board_review_service.signoff(
            "全拒展板", [{"photo_id": 21, "slot": "图一"}, {"photo_id": 22, "slot": "图二"}]
        )
        blocked = board_review_service.release(result["batch_id"], mode=MODE_PARTIAL, today=TODAY)
        self.assertIn("error", blocked)
        # 挂起模式允许全插槽等待换图
        held = board_review_service.release(result["batch_id"], mode=MODE_HOLD, today=TODAY)
        self.assertEqual(held["发布结果"]["状态"], RELEASE_HELD)


class HistoricalLicenseTests(unittest.TestCase):
    def setUp(self):
        reset_state()

    def test_issued_board_keeps_original_scope_after_revoke_and_swap(self):
        """先下发的展板保留当时两张图的许可信息，收回与换图都不回写历史。"""
        # 1) 历史展板：19、20 整组通过并完整下发
        historical = board_review_service.signoff(
            "上一期展板",
            [{"photo_id": 19, "slot": "图一"}, {"photo_id": 20, "slot": "图二"}],
        )
        first_release = board_review_service.release(
            historical["batch_id"], mode=MODE_PARTIAL, today=TODAY
        )["发布结果"]
        self.assertEqual(first_release["状态"], RELEASE_ISSUED)
        snapshot_ids = sorted(item["影像id"] for item in first_release["发布快照"]["允许使用"])
        self.assertEqual(snapshot_ids, [19, 20])

        # 2) 本期展板送审同一对图，排版期收回图20
        current = board_review_service.signoff(
            "本期展板",
            [{"photo_id": 19, "slot": "图一"}, {"photo_id": 20, "slot": "图二"}],
        )
        board_review_service.revoke_permission(20, "授权范围调整")
        second = board_review_service.release(
            current["batch_id"], mode=MODE_HOLD, today=TODAY
        )["发布结果"]
        board_review_service.swap_slot(second["id"], "图二", 23, today=TODAY)
        board_review_service.confirm_release(second["id"], today=TODAY)

        # 3) 回查上一期展板：冻结快照仍是 19+20、原许可仍为对外公开
        timeline = board_review_service.board_timeline("上一期展板")
        self.assertEqual(len(timeline["发布记录"]), 1)
        historical_record = timeline["发布记录"][0]
        self.assertEqual(
            sorted(item["影像id"] for item in historical_record["发布快照"]["允许使用"]),
            [19, 20],
        )
        photo20_in_snapshot = next(
            item for item in historical_record["发布快照"]["允许使用"]
            if item["影像id"] == 20
        )
        self.assertEqual(photo20_in_snapshot["公开许可"], "对外公开")

        # 4) 原图批准记录仍可查且只追加：初始授权条目原样保留
        history = board_review_service.license_history(20)
        self.assertNotIn("error", history)
        self.assertEqual(history["当前公开许可"], PERMISSION_REVOKED)
        initial = history["许可历史"][0]
        self.assertEqual(initial["变更类型"], "初始授权")
        self.assertEqual(initial["许可"], "对外公开")
        changes = [entry["变更类型"] for entry in history["许可历史"]]
        self.assertIn("收回许可", changes)
        self.assertEqual(changes[0], "初始授权")

    def test_swap_does_not_mutate_original_photo_license(self):
        signoff = board_review_service.signoff(
            "换图展板", [{"photo_id": 20, "slot": "图二"}]
        )
        board_review_service.revoke_permission(20, "授权范围调整")
        record = board_review_service.release(
            signoff["batch_id"], mode=MODE_HOLD, today=TODAY
        )["发布结果"]
        board_review_service.swap_slot(record["id"], "图二", 23, today=TODAY)

        photo20_history = board_review_service.license_history(20)["许可历史"]
        self.assertTrue(
            all(entry["许可"] == "对外公开" or entry["变更类型"] == "收回许可"
                for entry in photo20_history)
        )
        # 图23只新增自己的替换核对记录
        photo23_history = board_review_service.license_history(23)["许可历史"]
        self.assertEqual(photo23_history[0]["变更类型"], "初始授权")
        self.assertEqual(photo23_history[-1]["变更类型"], "替换图核对")

    def test_timeline_missing_board(self):
        self.assertIn("error", board_review_service.board_timeline("不存在的展板"))


class RouterWiringTests(unittest.TestCase):
    def test_router_and_app_importable(self):
        """路由已挂载且应用可正常构造。"""
        from app.main import app
        from app.routers import board_review

        paths = {getattr(route, "path", "") for route in board_review.router.routes}
        self.assertIn("/api/board-review/signoffs", paths)
        self.assertIn("/api/board-review/releases/{release_id}/swap-slot", paths)
        self.assertTrue(app.routes)
        self.assertTrue(board_review.router.routes)


if __name__ == "__main__":
    unittest.main(verbosity=2)
