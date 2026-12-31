"""Resolve package and contract edges together. Optional edges never enable providers."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from qonic_extension_api import ErrorCode, Service
from .manifest import Manifest, version


@dataclass(slots=True)
class Plan:
    order: list[str]
    reasons: dict[str, str]
    codes: dict[str, ErrorCode]
    edges: dict[str, set[str]]
    providers: dict[str, Service]

    def affected(self, key: str) -> list[str]:
        reached = {key}
        while more := {k for k, deps in self.edges.items() if k not in reached and reached.intersection(deps)}:
            reached.update(more)
        return sorted(reached - {key})


def plan(items: Mapping[str, Manifest]) -> Plan:
    result = Plan([], {}, {}, {owner: set(spec.dependencies) for owner, spec in items.items()}, {})

    def block(key: str, code: ErrorCode, explanation: str) -> None:
        result.codes.setdefault(key, code)
        result.reasons.setdefault(key, explanation)

    for owner, spec in sorted(items.items()):
        for key, service in spec.contracts.provides.items():
            prior = result.providers.setdefault(key, service)
            if prior.provider != owner:
                for duplicate in (owner, prior.provider):
                    block(duplicate, ErrorCode.SERVICE_CONFLICT, f"服务 {key} 重复登记")

    for owner, spec in items.items():
        if problem := spec.incompatibility():
            block(owner, ErrorCode.VERSION_INCOMPATIBLE, problem)
        for key, minimum in spec.dependencies.items():
            if key not in items:
                block(owner, ErrorCode.DEPENDENCY_MISSING, f"需要先安装 {key}")
            elif version(items[key].version) < version(minimum):
                block(owner, ErrorCode.VERSION_INCOMPATIBLE, f"需要 {key} {minimum} 或更高版本")
        for key, requirement in spec.contracts.consumes.items():
            if requirement.optional:
                continue
            service = result.providers.get(key)
            if not service:
                block(owner, ErrorCode.DEPENDENCY_MISSING, f"缺少必要服务 {key}")
                continue
            result.edges[owner].add(service.provider)
            if not requirement.accepts(service):
                block(owner, ErrorCode.VERSION_INCOMPATIBLE, f"需要兼容服务 {key} {requirement.minimum}")

    # Kahn order is stable across discovery order, including service-only edges.
    pending = set(items) - result.reasons.keys()
    while pending:
        ready = sorted(k for k in pending if pending.isdisjoint(result.edges[k]))
        if not ready:
            for owner in pending:
                block(owner, ErrorCode.DEPENDENCY_CYCLE, "必要依赖中存在循环")
            break
        for owner in ready:
            pending.remove(owner)
            blocked = next((k for k in sorted(result.edges[owner]) if k in result.reasons), None)
            if blocked:
                block(owner, ErrorCode.DEPENDENCY_MISSING, f"必要依赖 {blocked} 不可用")
            else:
                result.order.append(owner)
    return result


def resolve(items: Mapping[str, Manifest]) -> tuple[list[str], dict[str, str]]:
    result = plan(items)
    return result.order, result.reasons


def dependents(items: Mapping[str, Manifest], key: str) -> list[str]:
    return plan(items).affected(key)
