"""温度监测领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class TemperatureMonitorService(BaseModuleService):
    MODULE = "temperature_monitor"
    ENTITY = "温度记录"
    OPERATION_TERM = "确认正常"
    ACTION_HOLD = None
    LIST_FIELDS = ["记录编号", "对应桥梁", "测点位置", "箱梁温度", "环境温度", "温差效应", "记录人", "记录时间"]
    REQUIRED_FIELDS = ["记录编号", "对应桥梁", "测点位置"]
    STATUS_ORDER = ["已采集", "温差正常", "温差告警", "已分析"]
    ACTION_RULES = {"确认正常": "温差正常", "标记告警": "温差告警", "提交分析": "已分析"}
    NEGATIVE_ACTIONS = []
