"""伸缩缝监测领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ExpansionJointService(BaseModuleService):
    MODULE = "expansion_joint"
    ENTITY = "伸缩缝记录"
    OPERATION_TERM = "确认正常"
    ACTION_HOLD = None
    LIST_FIELDS = ["记录编号", "对应桥梁", "缝编号", "开合量", "堵塞程度", "破损状态", "记录人", "记录日期"]
    REQUIRED_FIELDS = ["记录编号", "对应桥梁", "缝编号"]
    STATUS_ORDER = ["已检查", "状态正常", "需清理", "需更换"]
    ACTION_RULES = {"确认正常": "状态正常", "安排清理": "需清理", "安排更换": "需更换"}
    NEGATIVE_ACTIONS = []
