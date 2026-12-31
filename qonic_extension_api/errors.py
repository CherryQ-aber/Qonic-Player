"""Stable, non-private errors for optional interoperability contracts."""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Mapping


class ErrorCode(StrEnum):
    CAPABILITY_UNAVAILABLE = "CAPABILITY_UNAVAILABLE"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    SERVICE_NOT_FOUND = "SERVICE_NOT_FOUND"
    SERVICE_DISABLED = "SERVICE_DISABLED"
    VERSION_INCOMPATIBLE = "VERSION_INCOMPATIBLE"
    INVALID_ARGUMENT = "INVALID_ARGUMENT"
    INVALID_PAYLOAD = "INVALID_PAYLOAD"
    DEPENDENCY_MISSING = "DEPENDENCY_MISSING"
    DEPENDENCY_CYCLE = "DEPENDENCY_CYCLE"
    REQUEST_CANCELLED = "REQUEST_CANCELLED"
    REQUEST_TIMEOUT = "REQUEST_TIMEOUT"
    QUEUE_FULL = "QUEUE_FULL"
    STALE_GENERATION = "STALE_GENERATION"
    PROVIDER_FAILED = "PROVIDER_FAILED"
    RESULT_UNKNOWN = "RESULT_UNKNOWN"
    SERVICE_CONFLICT = "SERVICE_CONFLICT"
    SOURCE_CONFLICT = "SOURCE_CONFLICT"
    SOURCE_INVALID = "SOURCE_INVALID"


@dataclass(frozen=True, slots=True)
class ErrorPolicy:
    """Remediation for a rejected request or final outcome, never a raw provider error."""

    reason: str
    retry: str
    effect_possible: bool
    action: str
    user_hint: str
    stop_feature: bool


ERRORS: Mapping[ErrorCode, ErrorPolicy] = MappingProxyType({
    ErrorCode.CAPABILITY_UNAVAILABLE: ErrorPolicy(
        "宿主无可用端口或功能未开放", "环境改变后", False, "隐藏该功能", "", True),
    ErrorCode.PERMISSION_DENIED: ErrorPolicy(
        "能力、服务或操作未获准", "修正声明和授权后", False, "停止调用并检查最小权限", "此功能尚未获准使用", True),
    ErrorCode.SERVICE_NOT_FOUND: ErrorPolicy(
        "没有安装声明该服务的提供方", "安装后", False, "保留独立功能并观察状态", "需要先安装对应扩展", False),
    ErrorCode.SERVICE_DISABLED: ErrorPolicy(
        "提供方已安装但没有活动登记", "重新可用后", False, "丢弃引用并等待恢复", "相关服务未启用", False),
    ErrorCode.VERSION_INCOMPATIBLE: ErrorPolicy(
        "主版本不同、版本过低或缺少约定操作", "更新后", False, "核对最低版本及操作", "需要兼容版本", True),
    ErrorCode.INVALID_ARGUMENT: ErrorPolicy(
        "参数、键、调用方式或重复登记无效", "修正参数后", False, "核对签名", "", False),
    ErrorCode.INVALID_PAYLOAD: ErrorPolicy(
        "字段、类型、取值或大小不符合契约", "修正数据后", False, "核对输入与查询结果结构", "", False),
    ErrorCode.DEPENDENCY_MISSING: ErrorPolicy(
        "必需包、服务或能力缺失", "依赖恢复后", False, "检查依赖图和用户选择", "缺少必要扩展或服务", True),
    ErrorCode.DEPENDENCY_CYCLE: ErrorPolicy(
        "必需边成环或调用形成回路", "拆环后", False, "改为可选观察或单向查询", "扩展依赖存在循环", True),
    ErrorCode.REQUEST_CANCELLED: ErrorPolicy(
        "查询取消或指令开始前取消", "仅新用户意图", False, "丢弃旧请求", "", False),
    ErrorCode.REQUEST_TIMEOUT: ErrorPolicy(
        "查询到期或指令开始前到期", "有界退避", False, "减少并发并核实可用性", "服务未及时响应", False),
    ErrorCode.QUEUE_FULL: ErrorPolicy(
        "待执行任务或回调额度已满", "有界退避", False, "合并读取并降低发送速度", "服务繁忙，请稍后再试", False),
    ErrorCode.STALE_GENERATION: ErrorPolicy(
        "激活已撤销或服务登记已更替", "重新发现后", False, "丢弃旧引用", "", False),
    ErrorCode.PROVIDER_FAILED: ErrorPolicy(
        "激活失败或查询处理异常", "恢复后", False, "降级并记录错误码", "相关扩展暂不可用", False),
    ErrorCode.RESULT_UNKNOWN: ErrorPolicy(
        "指令已进入处理器，未获得可信确认", "不得盲重试", True, "按原幂等键查询业务记录", "操作结果待确认", True),
    ErrorCode.SOURCE_CONFLICT: ErrorPolicy(
        "来源 ID 与扩展不一致、受保护或重复", "修正注册后", False, "每个扩展只用自身 ID 登记一次", "音乐源身份不匹配或已登记", True),
    ErrorCode.SOURCE_INVALID: ErrorPolicy(
        "目录类型、回调或播放声明无效", "修正声明后", False, "检查目录和媒体能力", "音乐源能力或处理器无效", True),
    ErrorCode.SERVICE_CONFLICT: ErrorPolicy(
        "同一服务 ID 有重复声明或注册", "解决冲突后", False, "核对所有者和版本命名空间", "服务登记冲突", True),
})


class SDKError(Exception):
    """A public pre-dispatch error. Catch by code, never by display text."""

    def __init__(self, code: ErrorCode) -> None:
        self.code = code
        super().__init__(code.value)
