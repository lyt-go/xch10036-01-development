"""支座监测领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class BearingMonitorService(BaseModuleService):
    MODULE = "bearing_monitor"
    ENTITY = "支座记录"
    OPERATION_TERM = "确认正常"
    ACTION_HOLD = None
    LIST_FIELDS = ["记录编号", "对应桥梁", "支座编号", "水平位移", "竖向位移", "转角", "记录人", "记录日期"]
    REQUIRED_FIELDS = ["记录编号", "对应桥梁", "支座编号"]
    STATUS_ORDER = ["已测量", "工作正常", "位移超限", "已维修"]
    ACTION_RULES = {"确认正常": "工作正常", "标记超限": "位移超限", "完成维修": "已维修"}
    NEGATIVE_ACTIONS = []
