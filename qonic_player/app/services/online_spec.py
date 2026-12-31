"""Non-sensitive, stage-specific reasons for refusing a proposed media stream."""
from mutagen.aac import AACInfo
from mutagen.mp3 import BitrateMode

from qonic_player.domain.media.provider import ResolutionError as Error

# Only fixed labels reach the UI. Never forward a media locator or a provider response.
SPEC_ERRORS = {
    Error.VERSION_MISMATCH: "所选录音与当前目录不一致，请刷新后重新选择",
    Error.CATALOG_MISMATCH: "来源的两份目录信息不一致，暂时无法确认音源",
    Error.VARIANT_CHANGED: "所选音质的文件信息已变化，请刷新曲目",
    Error.CATALOG_ACCESS: "来源未授予标准或更高音质的播放权限",
    Error.PURCHASE_REQUIRED: "此歌曲需要单独购买，若已购买请核对登录账号",
    Error.PURCHASE_UNKNOWN: "当前账号暂时无法核实购买状态，请稍后重试",
    Error.SOURCE_UNAVAILABLE: "当前来源未提供可播放音源",
    Error.CATALOG_LICENSE: "当前来源不支持这首歌的付费类型",
    Error.CATALOG_FEE: "歌曲详情与当前权益的付费标记不一致",
    Error.MEDIA_REDIRECT: "音频服务器要求跳转，未加载其他地址",
    Error.CATALOG_PAIR_MISSING: "未取得与这首歌对应的曲目和权限记录",
    Error.CATALOG_INFO_MISSING: "目录缺少有效的歌曲编号、状态、时长或费别",
    Error.CATALOG_RIGHTS_MISSING: "该曲的播放权限记录不完整",
    Error.CATALOG_TRIAL_UNKNOWN: "目录未说明该曲是否限于试听",
    Error.CATALOG_FILES_MISSING: "两份目录未提供完整的音质文件信息",
    Error.DELIVERY_ROW_MISSING: "取音源时未返回唯一的歌曲记录",
    Error.DELIVERY_STATUS_MISSING: "取音源时未返回有效的播放状态码",
    Error.DELIVERY_TRIAL_UNKNOWN: "返回音源未说明是否限于试听",
    Error.DELIVERY_ID_MISSING: "返回音源缺少有效的歌曲编号",
    Error.DELIVERY_FEE_MISSING: "返回音源缺少有效的付费标记",
    Error.DELIVERY_LEVEL_MISSING: "返回音源缺少音质档位",
    Error.DELIVERY_FILE_MISSING: "返回音源缺少音质文件编号，无法核对版本",
    Error.DELIVERY_FILE_UNCONFIRMED: "未能确认该版本，请刷新列表后重试",
    Error.DELIVERY_DIGEST_MISSING: "返回音源缺少文件摘要，无法核验完整性",
    Error.DELIVERY_EXPIRY_MISSING: "返回音源缺少地址有效期",
    Error.DELIVERY_SIZE_MISSING: "返回音源缺少文件大小",
    Error.DELIVERY_TYPE_MISSING: "返回音源缺少文件格式",
    Error.DELIVERY_ENCODING_MISSING: "返回音源缺少编码说明，无法独立核验",
    Error.DELIVERY_RATE_MISSING: "返回音源缺少采样率，无法独立核验",
    Error.DELIVERY_BITRATE_MISSING: "返回音源缺少码率，无法独立核验",
    Error.DELIVERY_REFUSED: "来源未批准这次播放请求",
    Error.DELIVERY_EMPTY: "当前来源未提供可播放音源，请稍后重试",
    Error.DELIVERY_LICENSE: "返回音源与目录的付费标记不一致",
    Error.MEDIA_REFUSED: "已取得播放地址，但音频服务器拒绝读取",
    Error.DELIVERY_RECORDING: "来源返回了不同的歌曲，已停止载入",
    Error.DELIVERY_FILE: "来源返回的音质文件编号与目录不一致",
    Error.DELIVERY_TIME: "音源与目录的时长差异过大，已停止载入",
    Error.DELIVERY_TIME_INVALID: "音源未返回有效的毫秒时长",
    Error.DELIVERY_SIZE: "返回音源的文件大小与所选音质不一致",
    Error.DELIVERY_RATE: "返回音源的采样率与所选音质不一致",
    Error.DELIVERY_BITRATE: "返回音源的码率与所选音质不一致",
    Error.MEDIA_TAG: "音频分段的版本标记格式不受支持",
    Error.MEDIA_TAG_MISSING: "服务器未提供音频分段的版本标记",
    Error.MEDIA_TAG_AMBIGUOUS: "同一音频分段返回了多个版本标记",
    Error.MEDIA_TAG_WEAK: "服务器仅提供弱版本标记，无法确认各段属于同一文件",
    Error.MEDIA_CHANGED: "播放期间音频文件已变化，请重新播放",
    Error.HEADER_SIZE: "音频文件大小与来源标注不一致",
    Error.HEADER_RATE: "音频头采样率与来源标注不一致",
    Error.HEADER_TIME: "音频头时长与来源标注不一致",
    Error.CATALOG_SOURCE: "账号音源与公开版本无法核对，未载入其他录音",
    Error.CATALOG_FLAGS: "来源未完整说明这首歌的音源类型",
    Error.CATALOG_RESTRICTED: "来源将此录音标为受限，无法确认完整版本",
    Error.CATALOG_TYPE: "此录音类型暂不支持，请选择其他版本",
    Error.CATALOG_CODEC: "目录中的文件格式与音质不匹配",
    Error.CATALOG_BITRATE: "目录中的 MP3 码率与音质档位不匹配",
    Error.CATALOG_LENGTH: "目录中的 MP3 大小与时长不匹配",
    Error.SAMPLE_RATE: "采样率不受支持，无损支持 44.1 或 48 kHz",
    Error.FORMAT: "来源返回的文件格式与所选音质不一致，请尝试其他音质",
    Error.DECODE: "Qt 无法解码该音质的音频",
    Error.ENCODING: "来源返回的编码声明与文件格式不一致，请尝试其他音质",
    Error.FLAC_HEADER: "音源缺少有效的 FLAC 文件头",
    Error.FLAC_METADATA_SIZE: "FLAC 文件头和内嵌信息超出 8 MiB 读取上限",
    Error.MEDIA_TYPE: "服务器返回的音频类型与无损格式不匹配",
    Error.MEDIA_RANGE: "服务器返回的音频分段范围或长度有误",
    Error.CHANNELS: "音源声道数不受支持，目前支持单声道和双声道",
    Error.BIT_DEPTH: "无损位深不受支持，目前支持 16 或 24 位 FLAC",
    Error.BITRATE_MISSING: "音频头中缺少有效码率",
    Error.AVERAGE_BITRATE: "文件大小与时长推算的平均码率和来源标注不一致",
    Error.MP3_BITRATE: "MP3 音频头码率与来源标注不一致",
    Error.MP3_HEADER: "未能从音源中识别有效的 MP3 音频帧",
    Error.MP3_TYPE: "服务器返回的内容类型与 MP3 不匹配",
    Error.MEDIA_METADATA: "来源返回的录音或音质字段无法解析",
}

PLAYBACK_ERRORS = {
    **SPEC_ERRORS,
    Error.DENIED: "来源拒绝或没有完整播放权限",
    Error.ADDRESS: "无法确认音源地址，请稍后重试",
    Error.SIZE: "文件大小超出当前媒体范围",
    Error.QUALITY: "没有通过核验的目标音质",
    Error.MISSING: "服务端的录音或权限信息不完整",
    Error.TRIAL: "仅提供试听或受试听限制",
    Error.INTEGRITY: "媒体未通过完整性校验",
    Error.UNAVAILABLE: "录音已下架或暂不可用",
    Error.AUTH_REQUIRED: "请登录当前音乐源，若登录已失效请重新登录",
    Error.TIMEOUT: "缓冲超时，请稍后重试",
    Error.SERVICE_UNAVAILABLE: "来源服务暂时不可用，请稍后重试",
    Error.NETWORK: "网络连接中断，请稍后重试",
    Error.INVALID_MEDIA: "音频信息不完整，已停止载入",
    Error.EXPIRED: "音源地址已失效，请重新选择",
    Error.CANCELLED: "已取消请求",
    Error.STALE: "音源请求已失效",
}

RECHECK_ERRORS = {
    **PLAYBACK_ERRORS,
    Error.SERVICE_UNAVAILABLE: "来源服务暂时不可用，请稍后重试",
    Error.NETWORK: "网络中断，无法复核音源",
    Error.TIMEOUT: "访问复核超时",
    Error.TRIAL: "复核时来源仅提供试听，已停止播放",
    Error.MISSING: "复核时录音或权限信息不完整，已停止播放",
    Error.UNAVAILABLE: "来源服务或录音暂不可用",
    Error.INTEGRITY: "完整性校验失败，已撤销音源",
    Error.INVALID_MEDIA: "音频数据无效或解码失败，已停止播放",
    Error.EXPIRED: "播放租约已到期",
    Error.AUTH_REQUIRED: "登录状态已失效，请重新登录",
    Error.DENIED: "来源已停用或访问被拒绝",
}


def delivery_message(error, report, *, preferred=None):
    """Only a managed adapter can supply a redacted, request-local explanation."""
    explain = getattr(report, "message", None)
    return explain(error, preferred=preferred) if explain else ""


def delivery_details(report):
    details = getattr(report, "details", None)
    return details() if details else ""


def stream_problem(info, spec, size, *, parsed_stream=False, actual_codec=None):
    """Check a parsed header against the exact candidate before handing it to Qt."""
    if size != spec.size:
        return Error.HEADER_SIZE
    if not 0 < info.sample_rate <= 384000 or (not parsed_stream and info.sample_rate != spec.rate):
        return Error.HEADER_RATE
    codec = (actual_codec or spec.codec).lower()
    # The first MPEG frame's bitrate and sampled ADTS frames cannot measure
    # VBR duration. Keep checking sample counts and indexed durations.
    estimate = parsed_stream and (
        (codec == "mp3" and getattr(info, "bitrate_mode", None) == BitrateMode.UNKNOWN)
        or (codec == "aac" and isinstance(info, AACInfo)))
    tolerance = min(2500, max(1100, spec.duration // 100)) if parsed_stream else 1100
    if not info.length or info.length <= 0 or (not estimate and abs(info.length * 1000 - spec.duration) > tolerance):
        return Error.HEADER_TIME
    if not 1 <= info.channels <= (8 if parsed_stream else 2):
        return Error.CHANNELS
    if codec == "flac" and info.bits_per_sample not in (range(4, 33) if parsed_stream else (16, 24)):
        return Error.BIT_DEPTH
    if not parsed_stream and not info.bitrate:
        return Error.BITRATE_MISSING
    if parsed_stream:
        if codec == "mp3" and getattr(info, "layer", 3) != 3:
            return Error.MP3_HEADER
        # Mutagen measured the actual frame rate/bitrate. Catalog rates are
        # advisory, particularly for VBR and lossless recordings.
        return None
    average = size * 8 / info.length
    if abs(average - spec.bitrate) > spec.bitrate * .05:
        # Older lossless listings sometimes use PCM's nominal kbps (e.g. 1411)
        # instead of compressed FLAC bandwidth. The delivery still has to match
        # the exact catalog file, and the decoder's compressed rate must agree.
        if codec != "flac":
            return Error.AVERAGE_BITRATE
        pcm = info.sample_rate * info.channels * info.bits_per_sample
        if (spec.bitrate not in (pcm, round(pcm / 1000) * 1000)
                or abs(average - info.bitrate) > info.bitrate * .05):
            return Error.AVERAGE_BITRATE
    if codec == "mp3" and abs(info.bitrate - spec.bitrate) > spec.bitrate * .03:
        return Error.MP3_BITRATE
    return None
