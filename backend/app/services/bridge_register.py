"""桥梁档案领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class BridgeRegisterService(BaseModuleService):
    MODULE = "bridge_register"
    ENTITY = "桥梁档案"
    OPERATION_TERM = "确认建档"
    ACTION_HOLD = None
    LIST_FIELDS = ["桥梁编号", "桥梁名称", "结构类型", "跨度等级", "建成年代", "管养单位", "登记人", "备注说明"]
    REQUIRED_FIELDS = ["桥梁编号", "桥梁名称", "结构类型"]
    STATUS_ORDER = ["待登记", "已建档", "维修中", "已封存"]
    ACTION_RULES = {"确认建档": "已建档", "标记维修": "维修中", "封存档案": "已封存"}
    NEGATIVE_ACTIONS = []
