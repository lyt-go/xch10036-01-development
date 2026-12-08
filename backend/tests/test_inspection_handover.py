"""未检部位交接单端到端场景测试。

复现业务剧本：
1. 东、西支座各一项巡检开始，下一班先领取东支座；
2. 上一班补报东支座真实检查签名和到场时间，交接单同时保留补报与下一班处置；
3. 核对重开：东支座按原现场结果先结（不新增任务），西支座欠项仍可派出；
4. 档案员封存桥梁时，西支座仍是待收件，封存被拦截并指明责任班组；
5. 西支座办结后才允许封存与结项，历史签名仍可查回，仓库只给一次正式结项。
"""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services import bridge_register as bridge_module
from app.services import inspection_handover as handover_module
from app.services import inspection_task as task_module
from app.services.bridge_register import BridgeRegisterService
from app.services.inspection_handover import (
    HANDOVER_MODULE,
    TASK_MODULE,
    InspectionHandoverService,
    split_parts,
)
from app.services.inspection_task import InspectionTaskService


@pytest.fixture(autouse=True)
def _isolated_store(tmp_path, monkeypatch):
    """每个用例独立仓库：切到临时数据库、重建 store 并刷新服务注册表。"""
    monkeypatch.setenv("WORKBENCH_DB", str(tmp_path / "handover.sqlite3"))
    import app.store as store_module
    import app.services.base as base_module
    import app.services.domain as domain_module
    import app.services as registry

    fresh = store_module.Store()
    store_module.store = fresh
    for module in (base_module, bridge_module, task_module, handover_module, domain_module):
        module.store = fresh
    registry.SERVICES["bridge_register"] = bridge_module.BridgeRegisterService()
    registry.SERVICES["inspection_task"] = task_module.InspectionTaskService()
    registry.SERVICES["inspection_handover"] = handover_module.InspectionHandoverService()
    yield


# 始终通过模块属性访问 store，夹具重建仓库后测试拿到的是最新实例
# （直接 `from app.store import store` 会在导入时绑定旧对象）
def _store():
    return handover_module.store

BRIDGE = "演练大桥"
EAST = "东支座"
WEST = "西支座"

# 测试方法共享同一内存仓库，用递增后缀保证桥名、编号互不污染
_seq = {"n": 0}


def _next_seq() -> int:
    _seq["n"] += 1
    return _seq["n"]


def _make_bridge() -> tuple[int, str]:
    seq = _next_seq()
    bridge_name = f"{BRIDGE}{seq}"
    service = BridgeRegisterService()
    entry, missing = service.create_entry({
        "桥梁编号": f"BRID-T{seq:02d}", "桥梁名称": bridge_name, "结构类型": "简支梁桥",
        "登记人": "档案员小钱",
    })
    assert entry is not None and not missing
    bridge_id = entry["id"]
    entry, msg = service.run_action(bridge_id, "确认建档")
    assert entry is not None, msg
    return bridge_id, bridge_name


def _make_handover(
    bridge_name: str,
    points: str = "东支座、西支座",
    *,
    source_task_id: int | None = None,
) -> dict:
    seq = _next_seq()
    service = InspectionHandoverService()
    values = {
        "交接单编号": f"HANDO-T{seq:02d}", "对应桥梁": bridge_name,
        "交班班组": "甲班巡检组", "接班班组": "乙班巡检组",
        "未检部位": points,
        "责任说明": "收班未检部位移交下一轮",
    }
    if source_task_id is not None:
        values["来源任务id"] = str(source_task_id)
    entry, missing = service.create_entry(values)
    assert entry is not None and not missing
    return entry


class TestPartSplit:
    def test_east_and_west_are_separate_items(self):
        assert split_parts("东支座、西支座") == [EAST, WEST]
        assert split_parts("东支座，西支座") == [EAST, WEST]
        # 去重保序，不能把两个支座归成一个项目
        assert split_parts("东支座、东支座、西支座") == [EAST, WEST]


class TestHandoverScenario:
    def setup_method(self):
        self.handover = InspectionHandoverService()
        self.tasks = InspectionTaskService()
        self.bridges = BridgeRegisterService()
        self.bridge_id, self.bridge_name = _make_bridge()

    # 规则：上一班提交了完工的部位不算未检
    def test_completed_part_excluded_from_handover(self):
        # 先登记一条东支座、西支座的巡检并把东支座完工
        task, missing = self.tasks.create_entry({
            "任务编号": f"INSP-T{_next_seq():02d}-EAST", "对应桥梁": self.bridge_name,
            "巡检类型": "日常巡检",
            "检查部位": EAST, "指派技师": "甲班巡检组",
        })
        assert task is not None and not missing
        east_id = task["id"]
        for action in ("派发任务", "开始执行", "完成任务"):
            task, msg = self.tasks.run_action(east_id, action)
            assert task is not None, msg

        entry = _make_handover(self.bridge_name, "东支座、西支座", source_task_id=east_id)
        names = [part["部位"] for part in entry["部位明细"]]
        assert names == [WEST], f"完工的东支座不应列入未检, got {names}"
        assert EAST not in entry["未检部位"]
        assert any("已完工剔除" in log["说明"] for log in entry["操作记录"])

    def test_full_handover_flow(self):
        entry = _make_handover(self.bridge_name)
        handover_id = entry["id"]
        assert [p["部位"] for p in entry["部位明细"]] == [EAST, WEST]

        # 1) 下一班签收：东、西支座各生成一条独立巡检待办
        entry, msg = self.handover.run_action(handover_id, "签收交接")
        assert entry is not None, msg
        assert entry["status"] == "已签收"
        todos = [
            row for row in _store().rows(TASK_MODULE)
            if row.get("来源交接单") == handover_id
        ]
        assert len(todos) == 2, "东、西支座必须是两项独立待办"
        assert sorted(row["检查部位"] for row in todos) == [EAST, WEST]
        assert all(row["status"] == "待派发" for row in todos)
        east_todo = next(row for row in todos if row["检查部位"] == EAST)
        west_todo = next(row for row in todos if row["检查部位"] == WEST)

        # 重复签收不允许，更不能再生成待办
        again, msg = self.handover.run_action(handover_id, "签收交接")
        assert again is None and "重复签收" in msg
        assert len([
            row for row in _store().rows(TASK_MODULE)
            if row.get("来源交接单") == handover_id
        ]) == 2

        # 2) 调度员从关联待办直接派发，先领走东支座；重复提交只记一次领取
        result, msg = self.tasks.run_action(east_todo["id"], "派发任务")
        assert result is not None and result["status"] == "已派发", msg
        assert result["领取次数"] == 1
        result, msg = self.tasks.run_action(east_todo["id"], "派发任务")
        assert result is not None, "重复派发应幂等成功"
        assert result["id"] == east_todo["id"] and result["领取次数"] == 1
        assert "只记一次领取" in msg
        # 下一班实际办理开始执行东支座（但尚未执行完）
        result, msg = self.tasks.run_action(east_todo["id"], "开始执行")
        assert result is not None and result["status"] == "执行中", msg

        # 西支座尚未派发，仍是待派发欠项
        assert _store().find(TASK_MODULE, west_todo["id"])["status"] == "待派发"

        # 3) 上一班补报东支座：真实检查签名+到场时间，交接单保留补报与下一班处置
        entry, msg = self.handover.run_action(handover_id, "补报检查", {
            "part": EAST, "signature": "刘巡检（甲班）",
            "arrived_at": "2026-09-05 16:40", "note": "东支座现场检查正常，晚交回签名",
        })
        assert entry is not None, msg
        east_part = next(p for p in entry["部位明细"] if p["部位"] == EAST)
        west_part = next(p for p in entry["部位明细"] if p["部位"] == WEST)
        assert east_part["补报签名"] == "刘巡检（甲班）"
        assert east_part["补报到场时间"] == "2026-09-05 16:40"
        assert east_part["部位状态"] == "证据冲突待核对", "已领取又来补报，两份证据冲突"
        assert west_part["部位状态"] == "已签收", "西支座不受东支座补报影响"

        # 补报缺少签名或到场时间时拒绝，责任凭据不能空
        bad, msg = self.handover.run_action(handover_id, "补报检查", {
            "part": WEST, "signature": "", "arrived_at": "2026-09-05 17:00",
        })
        assert bad is None and "签名和到场时间" in msg
        # 同一部位重复补报拒绝
        again, msg = self.handover.run_action(handover_id, "补报检查", {
            "part": EAST, "signature": "刘巡检（甲班）", "arrived_at": "2026-09-05 16:40",
        })
        assert again is None and "不能重复补报" in msg

        # 4) 证据冲突未核对前，档案员立即提交封存应被拦截，西支座仍是待收件
        blocked, msg = self.bridges.run_action(self.bridge_id, "封存档案")
        assert blocked is None, "存在未检欠项时不能提前封存"
        assert WEST in msg and "乙班巡检组" in msg, f"封存提示须指明欠项与责任班组: {msg}"

        # 未核对前结项同样被拦截
        blocked, msg = self.handover.run_action(handover_id, "结项归档")
        assert blocked is None and WEST in msg

        # 5) 核对重开：东支座按原现场结果先结，沿用原待办不新增任务
        entry, msg = self.handover.run_action(handover_id, "核对重开")
        assert entry is not None, msg
        east_part = next(p for p in entry["部位明细"] if p["部位"] == EAST)
        west_part = next(p for p in entry["部位明细"] if p["部位"] == WEST)
        assert east_part["部位状态"] == "已按现场结果办结"
        assert east_part["待办任务id"] == east_todo["id"], "必须沿用已领取的同一条任务"
        assert _store().find(TASK_MODULE, east_todo["id"])["status"] == "已完成"
        # 东支座自始至终只有一条任务，没有被当成两项独立任务
        east_rows = [
            row for row in _store().rows(TASK_MODULE)
            if row.get("来源交接单") == handover_id and row["检查部位"] == EAST
        ]
        assert len(east_rows) == 1
        # 西支座欠项保留，仍可派出
        assert west_part["部位状态"] == "已签收"
        assert _store().find(TASK_MODULE, west_todo["id"])["status"] == "待派发"
        west_task, msg = self.tasks.run_action(west_todo["id"], "派发任务")
        assert west_task is not None and west_task["status"] == "已派发", msg
        west_task, msg = self.tasks.run_action(west_todo["id"], "开始执行")
        assert west_task is not None, msg
        west_task, msg = self.tasks.run_action(west_todo["id"], "完成任务")
        assert west_task is not None and west_task["status"] == "已完成", msg

        # 西支座未办结前仍不能封存
        blocked, msg = self.bridges.run_action(self.bridge_id, "封存档案")
        assert blocked is None and WEST in msg

        # 西支座待办由接班班组完成后，结项时自动同步为检查办结；欠项清零
        closed, msg = self.handover.run_action(handover_id, "结项归档")
        assert closed is not None and closed["status"] == "已结项", msg
        fresh = _store().find(HANDOVER_MODULE, handover_id)
        west_part = next(p for p in fresh["部位明细"] if p["部位"] == WEST)
        assert west_part["部位状态"] == "已检查办结"
        second, msg = self.handover.run_action(handover_id, "结项归档")
        assert second is None and "只给一次结项" in msg

        # 7) 欠项清零后封存成功，档案说明由谁办结
        sealed, msg = self.bridges.run_action(self.bridge_id, "封存档案")
        assert sealed is not None and sealed["status"] == "已封存", msg
        assert "办结" in sealed["封存说明"]

        # 8) 历史签名仍能查回；交接单与待办的关联链路完整
        stored = _store().find(HANDOVER_MODULE, handover_id)
        east_part = next(p for p in stored["部位明细"] if p["部位"] == EAST)
        assert east_part["补报签名"] == "刘巡检（甲班）"
        assert east_part["补报到场时间"] == "2026-09-05 16:40"
        logs = [log["动作"] for log in stored["操作记录"]]
        assert "补报检查" in logs and "核对重开" in logs and "结项归档" in logs

        refs = _store().get_cross_refs(HANDOVER_MODULE, handover_id)
        task_refs = [r for r in refs["outgoing"] if r["module"] == TASK_MODULE]
        assert len(task_refs) == 2, "交接单须关联东、西两条巡检待办"

        back_refs = _store().get_cross_refs(TASK_MODULE, east_todo["id"])["incoming"]
        assert any(r["module"] == HANDOVER_MODULE for r in back_refs)

    def test_seal_blocked_while_west_remains_pending_even_after_east_resolved(self):
        """东边按原现场结果先结后，西边欠项仍不可放行封存。"""
        entry = _make_handover(self.bridge_name)
        handover_id = entry["id"]
        self.handover.run_action(handover_id, "签收交接")
        todos = {
            row["检查部位"]: row
            for row in _store().rows(TASK_MODULE) if row.get("来源交接单") == handover_id
        }
        # 只领取并执行东支座
        self.tasks.run_action(todos[EAST]["id"], "派发任务")
        self.tasks.run_action(todos[EAST]["id"], "开始执行")
        # 补报东支座并核对办结
        self.handover.run_action(handover_id, "补报检查", {
            "part": EAST, "signature": "刘巡检（甲班）", "arrived_at": "2026-09-05 16:40",
        })
        entry, msg = self.handover.run_action(handover_id, "核对重开")
        assert entry is not None, msg
        # 东支座已办结，西支座完全没动
        blocked, msg = self.bridges.run_action(self.bridge_id, "封存档案")
        assert blocked is None, "西支座欠项未办结，封存必须拦截"
        assert WEST in msg
        unresolved = InspectionHandoverService.unresolved_parts(self.bridge_name)
        assert [item["部位"] for item in unresolved] == [WEST]
        assert unresolved[0]["接班班组"] == "乙班巡检组"
