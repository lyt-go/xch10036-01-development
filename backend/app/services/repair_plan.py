"""维修方案领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class RepairPlanService(BaseModuleService):
    MODULE = "repair_plan"
    ENTITY = "维修方案"
    OPERATION_TERM = "提交审批"
    ACTION_HOLD = None
    LIST_FIELDS = ["方案编号", "对应病害", "维修工艺", "材料清单", "工期预估", "编制人", "方案状态", "备注说明"]
    REQUIRED_FIELDS = ["方案编号", "对应病害", "维修工艺"]
    STATUS_ORDER = ["编制中", "待审批", "已批准", "已竣工"]
    ACTION_RULES = {"提交审批": "待审批", "批准方案": "已批准", "竣工验收": "已竣工"}
    NEGATIVE_ACTIONS = []
