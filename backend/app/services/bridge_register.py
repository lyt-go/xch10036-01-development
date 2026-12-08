"""桥梁档案领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.inspection_handover import InspectionHandoverService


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

    def _run_action(self, entry_id, action):
        if action == "封存档案":
            entry = self.get_entry(entry_id)
            if entry is not None:
                # 已列入下一轮巡检的未检部位仍是待收件，不能因调度晚补报而提前封存
                unresolved = InspectionHandoverService.unresolved_parts(entry["桥梁名称"])
                if unresolved:
                    detail = "；".join(
                        f"{item['部位']}（责任班组 {item['接班班组']}，交接单 {item['交接单编号']}）"
                        for item in unresolved
                    )
                    return None, f"存在未检待收件，不能封存：{detail}"
        result = super()._run_action(entry_id, action)
        record, message = result
        if record is not None and action == "封存档案":
            # 档案须说明由谁办结
            record["封存说明"] = (
                f"封存时无未检欠项，在办巡检与交接部位均已由责任班组办结，封存人 {record.get('登记人', '档案员')}"
            )
        return result
