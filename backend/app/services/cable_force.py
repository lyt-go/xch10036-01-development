"""索力监测领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class CableForceService(BaseModuleService):
    MODULE = "cable_force"
    ENTITY = "索力记录"
    OPERATION_TERM = "提交测量"
    ACTION_HOLD = None
    LIST_FIELDS = ["记录编号", "对应桥梁", "拉索编号", "实测索力", "设计索力", "偏差率", "记录人", "记录日期"]
    REQUIRED_FIELDS = ["记录编号", "对应桥梁", "拉索编号"]
    STATUS_ORDER = ["已测量", "偏差正常", "超限告警", "已调索"]
    ACTION_RULES = {"提交测量": "偏差正常", "标记超限": "超限告警", "完成调索": "已调索"}
    NEGATIVE_ACTIONS = []
