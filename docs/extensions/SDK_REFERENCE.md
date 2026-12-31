# 公开 API 与数据类型

[开发手册](README.md) · [任务索引](capabilities.json) · [完整签名](SDK_REFERENCE.md) · [错误处置](ERROR_REFERENCE.md) · [机器目录](capabilities.json)

由公开 SDK 1.2.0 生成，宿主 API 1。

统一从 `qonic_extension_api` 导入。下列签名省去 self。无括号的是只读属性，有星号的参数必须按名称传递。返回 Release 的登记在本次激活内有效，在有效的控制操作中调用它即可幂等撤销。具体用途、约束、授权、线程、失败分支和运行示例见各组链接及[权限规则](PERMISSIONS.md)。

## 版本与目录

- `API_VERSION = 1`，`ACTIVITY_VERSION = 1`，`SDK_VERSION = '1.2.0'`。参见[兼容规则](README.md)。
- `CAPABILITIES` 为只读 ID 到 Capability 的映射，`PERMISSIONS` 为许可名冻结集合。`ERRORS` 是 ErrorCode 到 ErrorPolicy 的只读映射。
- `compatible(version: str, minimum: str) -> bool` 检查同主版本且不低于下限。`SDKError(code: ErrorCode)` 的 `code` 用于分支，完整处置见[错误表](ERROR_REFERENCE.md)。

## 可导入的别名

```text
Action = Callable[[], str | None]
Release = Callable[[], None]
SceneAction = Callable[[str, Mapping[str, str | bool | int | float | None]], dict]
Scalar = str | bool | int | float | None
Payload = Mapping[str, bool | int | str | tuple[DisplayItem, ...]]
Handler = Callable[[Request, Callable[[], bool]], Mapping[str, bool | int | str | tuple[DisplayItem, ...]]]
Completion = Callable[[Outcome], None]
MusicBrowse = Callable[[MusicQuery, Callable[[], bool]], MusicPage]
MusicCheck = Callable[[MusicRecording, Callable[[], bool]], bool]
MusicResolve = Callable[[MusicRecording, Callable[[], bool]], MusicAudio | None]
```

## Context

[使用约定与示例](PERMISSIONS.md)

```text
Context.capabilities -> Access
```

[使用约定与示例](api/services.md)

```text
Context.services -> Services
```

[使用约定与示例](LIFECYCLE.md)

```text
Context.profile -> str
Context.test_root -> Path | None
Context.status(text: str, *, guidance: str = '') -> None
Context.defer(cleanup: Release) -> Release
Context.demo -> bool
```

[使用约定与示例](api/storage.md)

```text
Context.storage -> Storage
Context.has_settings -> bool
Context.resource(relative: str) -> bytes
```

[使用约定与示例](api/activity.md)

```text
Context.activity_scope -> str
Context.activity_suspended -> bool
Context.inhibit_activity(suspended: bool) -> None
Context.observe_activity(consume: Callable[[tuple[Activity, ...]], bool], refresh: Callable[[str], None], *, metadata: bool = False) -> Release
Context.drain_activity() -> None
Context.capture_metadata(enabled: bool) -> None
Context.holdings(progress: Callable[[int], None], cancelled: Callable[[], bool]) -> Holdings
Context.holdings_revision() -> int
Context.confirm_holdings(snapshot: Holdings, expected: int) -> bool
Context.wake_activity() -> None
Context.present_media(token: str, media: Media, *, play: bool = False) -> None
Context.hide_media() -> None
```

[使用约定与示例](api/menu.md)

```text
Context.notice(key: str, title: str, detail: str, *, accent: str, special: bool, opened: Action, displayed: Action) -> None
Context.dismiss_notice() -> None
Context.menu(key: str, title: str, action: Action, *, icon: str = 'extensions', order: int = 100, enabled: bool = True, position: str = 'personal') -> Release
Context.update_menu(key: str, *, enabled: bool) -> None
Context.settings(key: str, title: str, description: str, action: Action | None = None) -> Release
Context.unread(key: str, kind: str, *, priority: int = 0) -> None
Context.notify(key: str, receipt: str, *, special: bool = False, priority: int = 0) -> bool
```

[使用约定与示例](api/refresh.md)

```text
Context.on_refresh(action: Callable[[], None]) -> Release
Context.request_refresh() -> bool
```

[使用约定与示例](api/music.md)

```text
Context.runtime_available(name: str) -> bool
Context.register_music_source(source: MusicSource, browse: MusicBrowse, *, check: MusicCheck | None = None, resolve: MusicResolve | None = None) -> Release
Context.music_source() -> MusicSource | None
Context.music_playback_state() -> str
Context.set_music_available(available: bool) -> None
```

[使用约定与示例](api/events.md)

```text
Context.subscribe(topic: str, action: Callable[[Event], None]) -> Release
```

[使用约定与示例](api/dependencies.md)

```text
Context.connected(extension_id: str) -> bool
```

[使用约定与示例](api/scene.md)

```text
Context.request_surface(key: str) -> bool
Context.request_scene(key: str) -> bool
Context.scene(key: str, entry: str, action: SceneAction, *, presented: tuple[str, ...] = (), replaceable: tuple[str, ...] = ()) -> Release
Context.open_scene(key: str) -> None
Context.invalidate_scene() -> None
Context.leave_scene() -> None
Context.theme(key: str, title: str) -> Release
Context.rhythm() -> RhythmFrame | None
```


## Access

[使用约定与示例](PERMISSIONS.md)

```text
Access.declared -> frozenset[str]
Access.granted -> frozenset[str]
Access.allows(capability_id: str, operation: str | None = None, *, minimum: str = '1.0.0') -> bool
```


## Services

[使用约定与示例](api/services.md)

```text
Services.provide(service_id: str, handlers: Mapping[str, Handler]) -> Callable[[], None]
Services.discover(service_id: str, *, minimum: str | None = None) -> ServiceStatus
Services.watch(service_id: str, action: Callable[[ServiceStatus], None]) -> Callable[[], None]
Services.query(service: Service, operation: str, payload: Payload, *, timeout_ms: int = 1000, correlation_id: str | None = None, on_result: Completion | None = None) -> Call
Services.command(service: Service, operation: str, payload: Payload, *, idempotency_key: str, timeout_ms: int = 1000, correlation_id: str | None = None, on_result: Completion | None = None) -> Call
```

[使用约定与示例](api/events.md)

```text
Services.subscribe(service_id: str, event: str, action: Callable[[BusinessEvent], None]) -> Callable[[], None]
Services.publish(service_id: str, event: str, payload: Payload, *, correlation_id: str | None = None) -> int
```


## Plugin

[使用约定与示例](LIFECYCLE.md)

```text
Plugin.register(context: Context) -> None
Plugin.activate() -> None
Plugin.deactivate() -> None
Plugin.shutdown() -> None
```


## Call

[使用约定与示例](api/services.md)

```text
Call.request_id -> str
Call.result -> Outcome | None
Call.cancel() -> bool
```


## Service

[使用约定与示例](api/services.md)

```text
Service.supports(name: str, mode: str) -> bool
```


## ServiceStatus

[使用约定与示例](api/services.md)

```text
ServiceStatus.available -> bool
```


## Field

[使用约定与示例](api/services.md)

```text
Field.accepts(value: object) -> bool
```


## Outbox

[使用约定与示例](api/delivery.md)

```text
Outbox.prepare(db: Connection) -> None
Outbox.enqueue(db: Connection, key: str, payload: Payload, *, correlation_id: str | None = None, now_ms: int | None = None) -> DeliveryState
Outbox.read(db: Connection, key: str) -> Delivery | None
Outbox.cancel(db: Connection, key: str) -> bool
```


## DeliveryWorker

[创建交付器](api/delivery.md)

```text
DeliveryWorker(outbox: Outbox, connect: Callable[[], Connection], eligible: Callable[[Connection, str, Payload], bool], *, batch: int = 8, max_attempts: int = 12, budget_ms: int = 604800000, timeout_ms: int = 1500, clock: Callable[[], int] | None = None) -> None
```

[使用约定与示例](api/delivery.md)

```text
DeliveryWorker.problem -> str
DeliveryWorker.start(services: Services | None, *, on_status: Callable[[ServiceStatus], None] | None = None) -> None
DeliveryWorker.wake() -> None
DeliveryWorker.close() -> None
```

## 可靠交付 · SDK 1.1

[事务和线程](api/delivery.md) · [状态与重试](api/receipts.md)

```text
business_digest(payload: Payload) -> str
DeliveryState.WAITING = 'waiting'
DeliveryState.OFFLINE = 'offline'
DeliveryState.PROCESSING = 'processing'
DeliveryState.AWAITING_ACK = 'awaiting_ack'
DeliveryState.SUCCEEDED = 'succeeded'
DeliveryState.DENIED = 'denied'
DeliveryState.UNKNOWN = 'result_unknown'
DeliveryState.RETRY = 'retry'
DeliveryState.RESTRICTED = 'restricted'
DeliveryState.MANUAL = 'manual'
DeliveryState.CANCELLED = 'cancelled'
DeliveryState.EXPIRED = 'expired'
DeliveryState.CONFLICT = 'conflict'
```

## qonic.collections.v1 · 1.0.0

提供包 `qonic.collections` 0.1.0，最低 SDK 1.1.0。按清单声明 services.use 与具体操作，订阅另加 events.subscribe。查询只读，grant 需来源资格与幂等键，changed 允许丢失。异步服务线程执行，撤销后重新发现。[参数和错误](api/collections.md) · [展示](api/reader.md)

```text
queries.lookup {"input": {"item": "reference"}, "output": {"status": ["owned", "unowned", "unknown", "denied"], "cards": "display_page"}}
queries.stats {"input": {"collection": "reference"}, "output": {"status": ["ready", "unknown", "denied"], "version": "business_key", "total": "int", "owned": "int"}}
queries.page {"input": {"collection": "reference", "offset": "offset", "limit": "limit", "version": "business_key"}, "output": {"status": ["ready", "unknown", "denied", "stale", "invalid"], "version": "business_key", "next_offset": "offset", "more": "bool", "cards": "display_page"}}
queries.epoch {"input": {}, "output": {"allowed": "bool", "epoch": "business_key"}}
queries.receipt {"input": {"business": "business_key", "digest": "fingerprint", "epoch": "business_key"}, "output": {"status": ["succeeded", "denied", "conflict", "expired", "unknown", "missing", "restricted"], "receipt": "business_key", "digest": "fingerprint", "result": "reference"}}
commands.grant {"input": {"epoch": "business_key", "fact": "reference", "revision": "int", "proof": "business_key", "evidence": "fingerprint"}, "output": {"status": ["succeeded", "denied", "conflict", "expired", "unknown", "missing", "restricted"], "receipt": "business_key", "digest": "fingerprint", "result": "reference"}}
events.changed {}
```

## sceneBridge · QML 专用

[页面与桥接约定](api/scene.md) · [媒体卡](api/activity.md)

```text
sceneBridge.mediaInfo -> QVariantMap
sceneBridge.state -> QVariantMap
sceneBridge.active -> bool
sceneBridge.playing -> bool
sceneBridge.reducedMotion -> bool
sceneBridge.demo -> bool
sceneBridge.integrated -> bool
sceneBridge.asset(name: str, fallback: str) -> QUrl
sceneBridge.pending -> bool
sceneBridge.send(action: str, data: QVariantMap) -> bool
sceneBridge.presented(action: str, data: QVariantMap) -> bool
sceneBridge.cancelPresentation() -> None
sceneBridge.close() -> None
```

## 不可变数据对象

字段顺序即构造参数顺序。未注明默认值的字段必填。宿主签发的票据、描述符和事实必须沿用原对象或原值，自行构造的数据不能获得调用权。

### [Delivery](api/receipts.md)

```text
key: str
state: DeliveryState
digest: str
request_id: str
correlation_id: str
created_ms: int
attempts: int
last_result: str
next_ms: int
needs_receipt: bool
receipt: Payload | None
```

### [Outbox](api/delivery.md)

```text
caller: str
profile: str
service_id: str
operation: str
receipt_query: str
fields: tuple[Field, ...]
minimum: str = '1.0.0'
```

### [Activity](api/activity.md)

```text
kind: str
utc_ms: int
utc_offset_minutes: int
object_id: str = ''
theme: str = ''
media: Media | None = None
sample: Transport | None = None
count: int | None = None
enabled: bool | None = None
holdings: Holdings | None = None
version: int = 1
available_favorites: int | None = None
playback_id: str = ''
```

### [BusinessEvent](api/events.md)

```text
event_id: str
service_id: str
event_type: str
producer: str
occurred_at_ms: int
correlation_id: str
sequence: int
scope: str
payload: Payload
schema_version: int = 1
```

### [Capability](PERMISSIONS.md)

```text
capability_id: str
version: str | None
status: Literal['available', 'adapter', 'planned', 'deprecated']
provider: str
required_permissions: tuple[str, ...]
dependencies: tuple[str, ...]
supported_operations: tuple[str, ...]
thread_policy: str
lifecycle_scope: str
failure_policy: str
documentation: str
introduced_version: str | None
deprecated_version: str | None = None
```

### [DisplayItem](api/reader.md)

```text
item: str
caption: str
art: str
owned: bool
masked: bool
```

### [ErrorPolicy](ERROR_REFERENCE.md)

```text
reason: str
retry: str
effect_possible: bool
action: str
user_hint: str
stop_feature: bool
```

### [Event](api/events.md)

```text
name: str
payload: Mapping[str, Scalar]
```

### [Field](api/services.md)

```text
name: str
kind: Literal['bool', 'int', 'choice', 'business_key', 'fingerprint', 'reference', 'offset', 'limit', 'display_page']
choices: tuple[str, ...] = ()
```

### [Holdings](api/activity.md)

```text
library: int
favorites: int
playlists: int
```

### [Media](api/activity.md)

```text
ref: str
source: str
title: str = ''
artist: str = ''
```

### [Operation](api/services.md)

```text
name: str
mode: Literal['query', 'command', 'event']
inputs: tuple[Field, ...]
outputs: tuple[Field, ...] = ()
```

### [Outcome](api/services.md)

```text
request_id: str
correlation_id: str
payload: Payload | None = None
error: ErrorCode | None = None
cause: ErrorCode | None = None
```

### [MusicAudio](api/music.md)

```text
recording: MusicRecording
pcm: bytes
sample_rate: int
channels: int
lyrics: str = ''
cover_png: bytes = b''
```

### [MusicEntry](api/music.md)

```text
kind: str
item_id: str
title: str
artist: str = ''
album: str = ''
artist_id: str = ''
album_id: str = ''
seconds: int = 0
count: int = 0
version: str = ''
pcm_sha256: str = ''
```

### [MusicPage](api/music.md)

```text
items: tuple[MusicEntry, ...]
more: bool = False
total: int | None = None
```

### [MusicQuery](api/music.md)

```text
kind: str
text: str
offset: int
limit: int
parent_kind: str = ''
parent_id: str = ''
```

### [MusicRecording](api/music.md)

```text
source_id: str
item_id: str
version: str
pcm_sha256: str
```

### [MusicSource](api/music.md)

```text
source_id: str
kinds: tuple[str, ...] = ('track',)
search: bool = False
playback: bool = False
seek: bool = False
lyrics: bool = False
artwork: bool = False
available: bool = True
```

### [Request](api/services.md)

```text
request_id: str
correlation_id: str
caller: str
service_id: str
operation: str
mode: Literal['query', 'command']
timeout_ms: int
idempotency_key: str | None
payload: Payload
schema_version: int = 1
```

### [RhythmFrame](api/scene.md)

```text
position_ms: int
pulse: float
energy: float
```

### [Service](api/services.md)

```text
service_id: str
provider: str
version: str
operations: tuple[Operation, ...]
generation: str = ''
```

### [ServiceStatus](api/services.md)

```text
service_id: str
version: str | None
service: Service | None
error: ErrorCode | None
```

### [Storage](api/storage.md)

```text
data: Path
settings: Path
cache: Path
backups: Path
legacy: Path | None = None
```

### [Transport](api/activity.md)

```text
action: str
monotonic_ms: int
utc_ms: int
utc_offset_minutes: int
generation: int
position_ms: int
duration_ms: int
rate_milli: int = 1000
sequence: int = 0
decoded: bool = False
decoded_us: int = 0
version: int = 1
onset_delay_ms: int = 0
```
