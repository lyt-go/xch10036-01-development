"""预应力监测领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class TendonMonitorService(BaseModuleService):
    MODULE = "tendon_monitor"
    ENTITY = "预应力记录"
    OPERATION_TERM = "确认正常"
    ACTION_HOLD = None
    LIST_FIELDS = ["记录编号", "对应桥梁", "钢束编号", "有效应力", "预应力损失", "损失率", "记录人", "记录日期"]
    REQUIRED_FIELDS = ["记录编号", "对应桥梁", "钢束编号"]
    STATUS_ORDER = ["已测量", "损失正常", "损失超限", "已评估"]
    ACTION_RULES = {"确认正常": "损失正常", "标记超限": "损失超限", "提交评估": "已评估"}
    NEGATIVE_ACTIONS = []
