"""风振监测领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class WindMonitorService(BaseModuleService):
    MODULE = "wind_monitor"
    ENTITY = "风振记录"
    OPERATION_TERM = "确认正常"
    ACTION_HOLD = None
    LIST_FIELDS = ["记录编号", "对应桥梁", "风速值", "风向角", "涡振振幅", "颤振临界", "记录人", "记录时间"]
    REQUIRED_FIELDS = ["记录编号", "对应桥梁", "风速值"]
    STATUS_ORDER = ["已采集", "风振正常", "风振超限", "已评估"]
    ACTION_RULES = {"确认正常": "风振正常", "标记超限": "风振超限", "提交评估": "已评估"}
    NEGATIVE_ACTIONS = []
