"""裂缝监测领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class CrackMonitorService(BaseModuleService):
    MODULE = "crack_monitor"
    ENTITY = "裂缝记录"
    OPERATION_TERM = "确认稳定"
    ACTION_HOLD = None
    LIST_FIELDS = ["记录编号", "对应桥梁", "裂缝位置", "裂缝宽度", "裂缝长度", "发展速率", "记录人", "记录日期"]
    REQUIRED_FIELDS = ["记录编号", "对应桥梁", "裂缝位置"]
    STATUS_ORDER = ["已测量", "稳定", "发展中", "已处理"]
    ACTION_RULES = {"确认稳定": "稳定", "标记发展": "发展中", "完成处理": "已处理"}
    NEGATIVE_ACTIONS = []
