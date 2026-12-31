"""Read-only formatting for the safety inspector. Keep decisions in safety.review."""
from pathlib import Path

from PySide6.QtCore import QUrl

CATEGORIES = {
    "exact": ("完全重复", "copies", "文件内容完全相同，可归并或保留独立歌曲。"),
    "similar": ("疑似重复", "search", "曲名、艺术家与时长相近，请先核实是否为同一版本。"),
    "changed": ("内容已变", "changed", "文件内容与记录不符。仅在确认仍是同一版本后更新。"),
    "missing": ("歌曲丢失", "missing", "未在原位置找到文件。可重新定位，保留占位可保留歌单和收藏。"),
    "offline": ("暂不可用", "recent", "音源目前无法访问，请检查设备连接和权限后重新检查。"),
    "failed": ("读取失败", "warning", "文件无法读取或尚未写完。请检查格式和权限后重试。"),
    "source": ("来源异常", "folders", "无法完整扫描此文件夹，请检查设备或目录权限。"),
    "unchecked": ("待检查", "locate", "请重新检查以确认音源可用性。"),
    "member": ("已归并音源", "albums", "同组共用首选音源，保留各自的歌单、收藏和历史。"),
}


def source(row, labels, grouped):
    minutes, seconds = divmod(round(row["duration_ms"] / 1000), 60)
    specs = []
    for key, divisor, unit in (("sample_rate_hz", 1000, "kHz"), ("bit_depth", 1, "bit"),
                               ("bitrate_bps", 1000, "kbps")):
        if row[key]:
            specs.append(f"{row[key]/divisor:g} {unit}")
    path = row["file_path"]
    role = ""
    if grouped:
        role = "默认音源" if row["preferred"] == row["track_id"] else "备用音源"
    artist = row["artist"] if row["artist"] and row["artist"] != "Unknown Artist" else "未知艺术家"
    return dict(key=row["track_id"], ready=row["state"] == "ready",
                title=row["title"], artist=artist, path=path, name=Path(path).name,
                url=QUrl.fromLocalFile(path).toString(), role=role, state=labels[row["state"]],
                format=row["format_name"], duration=f"{minutes}:{seconds:02d}", specs="  ·  ".join(specs))


def project(result, rows, sizes, labels, report):
    by_id = {row["track_id"]: row for row in rows}
    sections = {key: [] for key in CATEGORIES}
    for issue in result["items"]:
        row = by_id[issue["key"]]
        kind = issue["kind"]
        category = row["state"]
        records = [row]
        if kind == "pair":
            peer = by_id[issue["other"]]
            records.insert(0, peer)
            category = "exact" if peer["digest"] == row["digest"] else "similar"
        elif kind == "member":
            category = "member"
        sources = [source(r, labels, sizes[r["leader"]] > 1) for r in records]
        issue.update(category=category, sources=sources, group=row["leader"],
                     groupName=by_id[row["leader"]]["title"], preferred=row["preferred"] == row["track_id"])
        sections[category].append(issue)
    lines = report.splitlines()
    if lines:
        # A failed read for a known unavailable song is already represented by its issue.
        known = {row["file_path"] for row in rows if row["state"] in ("missing", "offline")}
        count = int(lines[0].split("来源异常 ")[1].split()[0]) if "来源异常 " in lines[0] else 0
        for i, path in enumerate(lines[1:]):
            category = "source" if i < count else "failed"
            if category == "failed" and path in known:
                continue
            sections[category].append(dict(kind="diagnostic", category=category, key="", other="",
                                            sources=[dict(name=Path(path).name or path, path=path)]))
    sections["member"].sort(key=lambda item: (item["group"], not item["preferred"]))
    result["sections"] = [dict(code=code, label=label, icon=icon, reason=reason, entries=sections[code])
                          for code, (label, icon, reason) in CATEGORIES.items() if sections[code]]
    result["scan"] = "  ·  ".join(lines[0].split(" · ")[:2]) if lines else "等待首次检查"
    return result