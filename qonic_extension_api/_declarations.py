"""Closed, bounded service declarations. No code lookup or imports from manifest strings."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import re
from types import MappingProxyType

from qonic_extension_api import (
    Field, Operation, SDKError, Service, compatible,
)

_NAME = re.compile(r"[a-z][a-z0-9_]{0,31}")
_DOMAIN = re.compile(r"[a-z][a-z0-9_-]{0,30}(?:\.[a-z][a-z0-9_-]{0,30})*")
_SENSITIVE = re.compile(r"cookie|token|credential|password|secret|authorization|account|url|uri|address|"
                        r"path|session|login|audio|pcm|profile|endpoint|private|raw|bearer", re.I)
_GROUPS = (("queries", "query"), ("commands", "command"), ("events", "event"))


@dataclass(frozen=True, slots=True)
class Requirement:
    minimum: str
    optional: bool
    operations: tuple[tuple[str, str], ...] = ()

    def accepts(self, service: Service) -> bool:
        return compatible(service.version, self.minimum) and all(
            service.supports(name, mode) for name, mode in self.operations)


@dataclass(frozen=True, slots=True)
class Contracts:
    sdk: str
    capabilities: Mapping[str, Requirement]
    provides: Mapping[str, Service]
    consumes: Mapping[str, Requirement]


def _check(condition: object) -> None:
    if not condition:
        raise ValueError("Invalid SDK declaration")


def _version(value: str) -> str:
    try:
        compatible(value, value)
    except SDKError:
        raise ValueError("Invalid contract version") from None
    return value


def _items(value: object, maximum: int) -> list:
    _check(type(value) is list and len(value) <= maximum)
    return value


def _operation(name: str) -> None:
    _check(type(name) is str and _NAME.fullmatch(name) and not _SENSITIVE.search(name))


def _fields(shape: dict, *, extended=False, page=False) -> tuple[Field, ...]:
    _check(type(shape) is dict and len(shape) <= 16)
    result = []
    for name, kind in shape.items():
        _operation(name)
        if (kind in ("bool", "int") or extended and (
                kind in ("business_key", "fingerprint", "reference", "offset", "limit")
                or page and kind == "display_page")):
            result.append(Field(name, kind))
        else:
            choices = _items(kind, 16)
            _check(choices and all(type(v) is str and _NAME.fullmatch(v) and not _SENSITIVE.search(v)
                                   for v in choices) and len(choices) == len(set(choices)))
            result.append(Field(name, "choice", tuple(choices)))
    return tuple(result)


def _service_id(key: str, version: str) -> None:
    _check(type(key) is str and len(key) <= 128 and _DOMAIN.fullmatch(key)
           and key.count(".") >= 2 and key.endswith(".v" + version.split(".")[0])
           and not version.startswith("0."))


def _declarations(entries: list, owner: str, permissions: frozenset[str], extended: bool) -> dict[str, Service]:
    result = {}
    for entry in _items(entries, 8):
        _check(type(entry) is dict and entry.keys() == {"id", "version", "queries", "commands", "events"})
        key, version = entry["id"], _version(entry["version"])
        _service_id(key, version)
        _check(key.startswith(owner + ".") and key not in result and "services.provide" in permissions)
        operations = []
        seen = set()
        for group, mode in _GROUPS:
            _check(type(entry[group]) is dict and len(entry[group]) <= 16)
            for name, shape in entry[group].items():
                _operation(name)
                _check(name not in seen)
                seen.add(name)
                if mode == "event":
                    _check("events.publish" in permissions)
                    operations.append(Operation(name, "event", _fields(shape, extended=extended)))
                else:
                    _check(type(shape) is dict and shape.keys() == {"input", "output"})
                    inputs = _fields(shape["input"], extended=extended)
                    outputs = _fields(shape["output"], extended=extended, page=mode == "query")
                    _check(sum(f.kind == "display_page" for f in outputs) <= 1)
                    operations.append(Operation(name, mode, inputs, outputs))
        _check(operations and len(operations) <= 32)
        result[key] = Service(key, owner, version, tuple(operations))
    return result


def _requirements(entries: list, permissions: frozenset[str], services: bool) -> dict[str, Requirement]:
    required = {"id", "minVersion", "optional"}
    if services:
        required.update(group for group, _ in _GROUPS)
    result = {}
    for entry in _items(entries, 32):
        _check(type(entry) is dict and entry.keys() == required and type(entry["optional"]) is bool)
        key, minimum = entry["id"], _version(entry["minVersion"])
        _check(type(key) is str and len(key) <= 128 and _DOMAIN.fullmatch(key) and key not in result)
        operations = {}
        if services:
            _service_id(key, minimum)
            _check("services.use" in permissions)
            for group, mode in _GROUPS:
                for name in _items(entry[group], 16):
                    _operation(name)
                    _check(name not in operations and (mode != "event" or "events.subscribe" in permissions))
                    operations[name] = mode
            _check(len(operations) <= 32)
        result[key] = Requirement(minimum, entry["optional"], tuple(operations.items()))
    return result


def parse_contracts(doc: dict, permissions: frozenset[str]) -> Contracts:
    sdk = _version(doc.get("minSdkVersion", "1.0.0"))
    extended = compatible(sdk, "1.1.0")
    _check(extended or "control.refresh" not in permissions)
    provides = _declarations(doc.get("providedServices", []), doc["id"], permissions, extended)
    consumes = _requirements(doc.get("serviceDependencies", []), permissions, True)
    _check(not provides.keys() & consumes.keys())
    caps = _requirements(doc.get("capabilityDependencies", []), permissions, False)
    return Contracts(sdk, MappingProxyType(caps), MappingProxyType(provides), MappingProxyType(consumes))
