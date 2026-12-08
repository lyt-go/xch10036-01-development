"""未检部位交接单领域服务。

业务规则（部位级，不允许把东、西支座合并成一个项目）：
- 登记交接单时按部位逐条拆分；上一班已提交完工的部位不列入未检。
- 下一班签收：每个未检部位生成一条独立的巡检待办，重复签收只记一次领取。
- 补报检查：上一班晚到的现场检查签名和到场时间永久保留在部位明细上；
  若该部位已被下一班领取，则形成两份证据冲突，等待核对。
- 核对重开：对补报成立的部位按原现场结果先办结（沿用已领取的待办，不新增任务），
  其余欠项（如西支座）仍可派出。
- 结项归档：仓库只给一次正式结项；仍有部位未办结时拒绝结项并指明责任班组。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.services.domain import on_inspection_done
from app.store import store

HANDOVER_MODULE = "inspection_handover"
TASK_MODULE = "inspection_task"
BRIDGE_MODULE = "bridge_register"

# 部位字符串的允许分隔符：东支座、西支座必须各自成为一项
PART_SPLITTERS = ("，", "、", "；", ";", ",")

# 部位明细的终态：处于这些状态的部位视为已办结
RESOLVED_PART_STATUS = ("已按现场结果办结", "已检查办结")
UNRESOLVED_PART_STATUS = ("待签收", "已签收", "证据冲突待核对")


def split_parts(text: str) -> list[str]:
    """把检查部位文本拆成独立部位，空串去重保序。"""
    parts: list[str] = []
    chunks = [text or ""]
    for mark in PART_SPLITTERS:
        chunks = [piece for chunk in chunks for piece in chunk.split(mark)]
    for piece in chunks:
        name = piece.strip()
        if name and name not in parts:
            parts.append(name)
    return parts


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _next_id(rows: list[dict[str, Any]]) -> int:
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


def _find_part(entry: dict[str, Any], part_name: str) -> dict[str, Any] | None:
    return next(
        (item for item in entry.get("部位明细", []) if item.get("部位") == part_name),
        None,
    )


def _bridge_completed_parts(bridge_name: str, source_task_ids: set[int] | None = None) -> set[str]:
    """该桥梁本轮巡检中已提交完工（巡检任务已完成）的部位集合。

    只统计登记时显式指定的上一轮任务（来源任务id），避免把后续轮次
    补检完成的部位误当成历史完工，导致新交接单无部位可移交。
    """
    done: set[str] = set()
    for task in store.rows(TASK_MODULE):
        if task.get("对应桥梁") != bridge_name:
            continue
        if task.get("status") != "已完成":
            continue
        if source_task_ids is not None and int(task.get("id", 0)) not in source_task_ids:
            continue
        done.update(split_parts(str(task.get("检查部位", ""))))
    return done


def _make_todo(entry: dict[str, Any], part: dict[str, Any]) -> dict[str, Any]:
    """为一个未检部位生成一条独立的巡检待办。"""
    rows = store.rows(TASK_MODULE)
    task_id = _next_id(rows)
    task_no = f"INSP-H{entry['id']:03d}-{task_id}"
    todo = {
        "id": task_id,
        "status": "待派发",
        "pending": True,
        "abnormal": False,
        "任务编号": task_no,
        "对应桥梁": entry["对应桥梁"],
        "巡检类型": "交接补检",
        "计划日期": _now()[:10],
        "检查部位": part["部位"],
        "指派技师": entry["接班班组"],
        "任务状态": "待派发",
        "备注说明": f"由未检部位交接单 {entry['交接单编号']} 签收生成，责任班组：{entry['接班班组']}",
        "来源交接单": entry["id"],
        "交接部位": part["部位"],
        "领取次数": 0,
    }
    rows.append(todo)
    part["待办任务id"] = task_id
    part["待办任务编号"] = task_no
    return todo


class InspectionHandoverService:
    MODULE = HANDOVER_MODULE
    ENTITY = "未检部位交接单"
    LIST_FIELDS = [
        "交接单编号", "对应桥梁", "交班班组", "接班班组",
        "未检部位", "交接状态", "责任说明",
    ]
    REQUIRED_FIELDS = ["交接单编号", "对应桥梁", "交班班组", "接班班组", "未检部位"]
    STATUS_ORDER = ["待签收", "已签收", "核对中", "已结项"]
    ACTION_RULES = {
        "签收交接": "已签收",
        "补报检查": "已签收",
        "核对重开": "核对中",
        "结项归档": "已结项",
    }

    # ----- 通用查询骨架，与 BaseModuleService 保持一致 -----
    def list_entries(
        self,
        *,
        filters: dict[str, str] | None = None,
        keyword: str | None = None,
        status: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        rows = list(store.rows(self.MODULE))
        for field, expected in (filters or {}).items():
            if field in self.LIST_FIELDS:
                rows = [
                    row for row in rows
                    if expected.casefold() in str(row.get(field, "")).casefold()
                ]
        if keyword and self.LIST_FIELDS:
            field = self.LIST_FIELDS[0]
            rows = [
                row for row in rows
                if keyword.casefold() in str(row.get(field, "")).casefold()
            ]
        if status:
            rows = [row for row in rows if row.get("status") == status]
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return store.find(self.MODULE, entry_id)

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        with store.edit(self.MODULE):
            return self._create_entry(values)

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [
            field for field in self.REQUIRED_FIELDS
            if not str(values.get(field) or "").strip()
        ]
        if missing:
            return None, missing

        rows = store.rows(self.MODULE)
        handover_no = str(values.get("交接单编号", "")).strip()
        if any(row.get("交接单编号") == handover_no for row in rows):
            return None, [f"交接单编号 {handover_no} 已存在，不能重复登记"]
        raw_parts = split_parts(str(values.get("未检部位", "")))
        # 可选：登记时指明上一轮巡检任务，只有这些任务里完工的部位才从交接范围剔除
        source_ids = {
            int(item) for item in str(values.get("来源任务id", "")).replace("，", ",").split(",")
            if item.strip().isdigit()
        }
        completed = _bridge_completed_parts(
            str(values.get("对应桥梁", "")), source_ids if source_ids else None,
        )
        # 未指定来源任务时不做历史完工剔除，防止把其他轮次的完工误算进来
        if not source_ids:
            completed = set()
        # 上一班提交了完工的部位不算未检；东、西支座各自独立判断
        pending_parts = [name for name in raw_parts if name not in completed]
        excluded = [name for name in raw_parts if name in completed]
        if not pending_parts:
            return None, ["未检部位均已由上一班完工提交，无需建立交接单"]

        entry: dict[str, Any] = {
            "id": _next_id(rows),
            "status": self.STATUS_ORDER[0],
            "pending": True,
            "abnormal": False,
        }
        for field in self.LIST_FIELDS:
            entry[field] = values.get(field)
        entry["未检部位"] = "、".join(pending_parts)
        entry["部位明细"] = [
            {
                "部位": name,
                "部位状态": "待签收",
                "待办任务id": None,
                "待办任务编号": None,
                "补报签名": "",
                "补报到场时间": "",
                "补报说明": "",
                "补报时间": "",
                "领取时间": "",
                "处置结果": "",
            }
            for name in pending_parts
        ]
        entry["操作记录"] = [
            {
                "时间": _now(),
                "动作": "登记交接",
                "说明": (
                    f"交班班组 {values.get('交班班组')} 移交未检部位 {entry['未检部位']}"
                    + (f"；已完工剔除：{'、'.join(excluded)}" if excluded else "")
                ),
            }
        ]
        if excluded:
            entry["操作记录"][-1]["说明"] += "（完工部位不列入未检责任）"
        rows.append(entry)
        return entry, []

    def run_action(
        self,
        entry_id: int,
        action: str,
        extra: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        if action not in self.ACTION_RULES:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        handler = {
            "签收交接": self._sign,
            "补报检查": self._supplement,
            "核对重开": self._review,
            "结项归档": self._close,
        }[action]
        with store.edit_modules(self.MODULE, TASK_MODULE):
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            if entry["status"] == "已结项":
                return None, "交接单已正式结项，仓库只给一次结项，不能再办理"
            return handler(entry, extra or {})

    # ----- 动作：下一班签收，部位明细落成巡检待办 -----
    def _sign(
        self, entry: dict[str, Any], extra: dict[str, Any]
    ) -> tuple[dict[str, Any], str]:
        if entry["status"] != "待签收":
            return None, f"交接单当前为「{entry['status']}」，不能重复签收"
        created: list[str] = []
        for part in entry["部位明细"]:
            if part["部位状态"] != "待签收":
                continue
            todo = _make_todo(entry, part)
            store.add_cross_ref(
                HANDOVER_MODULE, entry["id"], TASK_MODULE, todo["id"], "handover_to_todo",
            )
            part["部位状态"] = "已签收"
            part["领取时间"] = _now()
            created.append(f"{part['部位']}→{todo['任务编号']}")
        if not created:
            return None, "没有待签收的部位，签收未生效"
        entry["status"] = "已签收"
        entry["pending"] = True
        entry["操作记录"].append({
            "时间": _now(),
            "动作": "签收交接",
            "说明": f"接班班组 {entry['接班班组']} 签收并生成巡检待办：{'；'.join(created)}",
        })
        return entry, f"交接单已签收，{len(created)} 个未检部位已落入巡检待办"

    # ----- 动作：上一班补报现场检查结果（签名+到场时间为凭据） -----
    def _supplement(
        self, entry: dict[str, Any], extra: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        part_name = str(extra.get("part") or "").strip()
        signature = str(extra.get("signature") or "").strip()
        arrived_at = str(extra.get("arrived_at") or "").strip()
        note = str(extra.get("note") or "").strip()
        part = _find_part(entry, part_name) if part_name else None
        if part is None:
            return None, f"交接单上找不到部位「{part_name}」，东、西支座须分别补报"
        if not signature or not arrived_at:
            return None, "补报必须提供真实检查签名和到场时间，作为未检责任凭据"
        if part.get("补报签名"):
            return None, f"部位「{part_name}」的补报凭据已留存，不能重复补报"

        part["补报签名"] = signature
        part["补报到场时间"] = arrived_at
        part["补报说明"] = note
        part["补报时间"] = _now()

        claimed = bool(part.get("待办任务id"))
        if claimed:
            # 下一班已实际领走但尚未执行：两份证据冲突，挂起核对
            part["部位状态"] = "证据冲突待核对"
            part["处置结果"] = "上一班补报与下一班领取并存，证据冲突待核对"
            message = (
                f"部位「{part_name}」补报已留存；该部位已被 {entry['接班班组']} 领取，"
                "两份证据冲突，需核对重开后按原现场结果办理"
            )
        else:
            part["部位状态"] = "已签收"
            message = f"部位「{part_name}」补报已留存，待下一班核对"
        entry["操作记录"].append({
            "时间": _now(),
            "动作": "补报检查",
            "说明": (
                f"{part_name}：{entry['交班班组']}补报签名 {signature}，"
                f"到场时间 {arrived_at}"
                + ("（与下一班领取冲突）" if claimed else "")
            ),
        })
        return entry, message

    # ----- 动作：核对重开，按原现场结果办结东支座，西支座欠项保留 -----
    def _review(
        self, entry: dict[str, Any], extra: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        if entry["status"] not in ("已签收", "核对中"):
            return None, f"交接单当前为「{entry['status']}」，不能核对重开"
        handled: list[str] = []
        for part in entry["部位明细"]:
            if part["部位状态"] != "证据冲突待核对":
                continue
            if not part.get("补报签名") or not part.get("补报到场时间"):
                continue
            task = store.find(TASK_MODULE, part["待办任务id"]) if part.get("待办任务id") else None
            if task is None:
                return None, f"部位「{part['部位']}」关联的巡检待办缺失，无法核对"
            # 沿用下一班已领取的同一条待办办结，绝不新增第二条东支座任务
            task["status"] = "已完成"
            task["pending"] = False
            task["任务状态"] = "已完成"
            task["备注说明"] = (
                f"{task.get('备注说明', '')}；核对后按上一班原现场结果办结，"
                f"检查签名 {part['补报签名']}，到场时间 {part['补报到场时间']}"
            )
            on_inspection_done(task)
            part["部位状态"] = "已按现场结果办结"
            part["处置结果"] = (
                f"按上一班原现场结果先结（签名 {part['补报签名']}，"
                f"到场 {part['补报到场时间']}），沿用待办 {part['待办任务编号']}"
            )
            handled.append(part["部位"])

        if not handled:
            return None, "没有证据冲突且补报凭据齐全的部位可核对"
        entry["status"] = "核对中"
        entry["操作记录"].append({
            "时间": _now(),
            "动作": "核对重开",
            "说明": (
                f"按原现场结果办结：{'、'.join(handled)}；"
                "其余未检欠项仍保留在巡检待办，可继续派出"
            ),
        })
        self._refresh_pending(entry)
        return entry, f"核对完成：{'、'.join(handled)} 按原现场结果办结，其余欠项仍可派出"

    # ----- 动作：仓库正式结项，只允许一次且欠项不放行 -----
    def _close(
        self, entry: dict[str, Any], extra: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        self._sync_finished_todos(entry)
        unresolved = [
            part for part in entry["部位明细"]
            if part["部位状态"] not in RESOLVED_PART_STATUS
        ]
        if unresolved:
            names = "、".join(part["部位"] for part in unresolved)
            return (
                None,
                f"仍有未检欠项 {names}，责任班组 {entry['接班班组']} 未办结，不能正式结项",
            )
        entry["status"] = "已结项"
        entry["pending"] = False
        entry["交接状态"] = "已结项"
        entry["操作记录"].append({
            "时间": _now(),
            "动作": "结项归档",
            "说明": f"全部部位办结，仓库给予一次正式结项，归档责任班组 {entry['接班班组']}",
        })
        return entry, "交接单全部部位已办结，正式结项归档"

    # ----- 封存桥梁前的欠项校验，供桥梁档案服务调用 -----
    @staticmethod
    def open_handovers_for_bridge(bridge_name: str) -> list[dict[str, Any]]:
        return [
            row for row in store.rows(HANDOVER_MODULE)
            if row.get("对应桥梁") == bridge_name and row.get("status") != "已结项"
        ]

    @staticmethod
    def unresolved_parts(bridge_name: str) -> list[dict[str, Any]]:
        """封存校验口径：以交接单部位明细的状态为准。

        待办完工只代表班组检查完成，交接单仍须在结项时同步登记办结；
        调度晚补报、晚完工都不能让档案提前封存。
        """
        result: list[dict[str, Any]] = []
        for row in store.rows(HANDOVER_MODULE):
            if row.get("对应桥梁") != bridge_name or row.get("status") == "已结项":
                continue
            for part in row.get("部位明细", []):
                if part.get("部位状态") in RESOLVED_PART_STATUS:
                    continue
                result.append({
                    "交接单编号": row.get("交接单编号"),
                    "接班班组": row.get("接班班组"),
                    **part,
                })
        return result

    def _sync_finished_todos(self, entry: dict[str, Any]) -> None:
        """关联巡检待办已完成的部位，同步登记为班组检查办结。"""
        for part in entry["部位明细"]:
            if part["部位状态"] in RESOLVED_PART_STATUS:
                continue
            task_id = part.get("待办任务id")
            if not task_id:
                continue
            task = store.find(TASK_MODULE, task_id)
            if task and task.get("status") == "已完成":
                part["部位状态"] = "已检查办结"
                part["处置结果"] = (
                    f"{entry['接班班组']} 完成巡检待办 {part.get('待办任务编号')}，检查办结"
                )
        self._refresh_pending(entry)

    def _refresh_pending(self, entry: dict[str, Any]) -> None:
        entry["pending"] = any(
            part["部位状态"] not in RESOLVED_PART_STATUS for part in entry["部位明细"]
        )

    def domain_snapshot(self) -> dict[str, Any]:
        rows = store.rows(self.MODULE)
        by_status = {
            status: sum(1 for row in rows if row.get("status") == status)
            for status in self.STATUS_ORDER
        }
        return {
            "module": self.MODULE,
            "entity": self.ENTITY,
            "artifact": "未检部位交接状态记录",
            "count": len(rows),
            "by_status": by_status,
            "abnormal": sum(
                1 for row in rows
                if any(p.get("部位状态") == "证据冲突待核对" for p in row.get("部位明细", []))
            ),
        }
