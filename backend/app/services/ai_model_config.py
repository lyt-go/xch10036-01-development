"""AI模型配置领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class AiModelConfigService(BaseModuleService):
    MODULE = "ai_model_config"
    ENTITY = "模型配置"
    OPERATION_TERM = "开始训练"
    ACTION_HOLD = None
    LIST_FIELDS = ["模型编号", "模型名称", "预测目标", "输入特征", "模型参数", "训练状态", "配置人", "更新时间"]
    REQUIRED_FIELDS = ["模型编号", "模型名称", "预测目标"]
    STATUS_ORDER = ["待训练", "训练中", "已部署", "已回退"]
    ACTION_RULES = {"开始训练": "训练中", "部署模型": "已部署", "回退版本": "已回退"}
    NEGATIVE_ACTIONS = []
