"""巡检任务领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.domain import on_inspection_done


class InspectionTaskService(BaseModuleService):
    MODULE = "inspection_task"
    ENTITY = "巡检任务"
    OPERATION_TERM = "派发任务"
    ACTION_HOLD = None
    LIST_FIELDS = ["任务编号", "对应桥梁", "巡检类型", "计划日期", "检查部位", "指派技师", "任务状态", "备注说明"]
    REQUIRED_FIELDS = ["任务编号", "对应桥梁", "巡检类型"]
    STATUS_ORDER = ["待派发", "已派发", "执行中", "已完成"]
    ACTION_RULES = {"派发任务": "已派发", "开始执行": "执行中", "完成任务": "已完成"}
    NEGATIVE_ACTIONS = []

    def _run_action(self, entry_id, action):
        # 交接单签收生成的待办带「来源交接单」，派发即领取；重复提交只记一次领取，
        # 同一部位始终是同一条任务，不会被拆成两项。
        if action == "派发任务":
            entry = self.get_entry(entry_id)
            if entry is not None and entry.get("来源交接单") and entry.get("status") == "已派发":
                entry["领取次数"] = int(entry.get("领取次数", 0))
                return entry, "该部位待办已领取，重复提交只记一次领取，未生成新任务"
        result = super()._run_action(entry_id, action)
        entry, message = result
        if entry is not None and action == "派发任务" and entry.get("来源交接单"):
            entry["领取次数"] = int(entry.get("领取次数", 0)) + 1
        return result

    def _post_action(self, entry, action):
        if action == "完成任务":
            on_inspection_done(entry)
