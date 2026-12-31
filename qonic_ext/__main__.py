"""Qonic Extension SDK • 本地创建、校验、打包与检查，不加载扩展代码。"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

from . import build, signing, template


def main(argv=None):
    cli = argparse.ArgumentParser(prog="python -m qonic_ext", description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="创建菜单与独立存档示例")
    init.add_argument("path", type=Path)
    init.add_argument("--id", required=True)
    init.add_argument("--author", required=True)
    init.add_argument("--name", default="轻触计数")
    commands.add_parser("validate", help="检查目录、入口和现有清单摘要").add_argument("path", type=Path)
    pack = commands.add_parser("build", help="重算包内 files 并生成 .qonicext，不修改源目录")
    pack.add_argument("path", type=Path)
    pack.add_argument("-o", "--output", type=Path)
    pack.add_argument("--key", type=Path, help="可选的 Windows .qonickey")
    commands.add_parser("inspect", help="核验 .qonicext 内容与签名").add_argument("path", type=Path)
    commands.add_parser("keygen", help="Windows 用户生成发布者密钥").add_argument("path", type=Path)
    args = cli.parse_args(argv)
    try:
        if args.command == "keygen":
            print("发布者公钥 SHA-256", signing.generate(args.path))
            return 0
        if args.command == "init":
            template.create(args.path, args.id, args.author, args.name)
        if args.command == "inspect":
            package = build.inspect(args.path)
        else:
            package, raw = build.build(args.path, refresh=args.command == "build", key=getattr(args, "key", None))
        spec = package.manifest
        if issue := spec.incompatibility():
            raise ValueError("manifest.json " + issue)
        if args.command == "build":
            target = args.output or Path(f"{spec.id}-{spec.version}.qonicext")
            if target.suffix.lower() != ".qonicext" or target.resolve().is_relative_to(args.path.resolve()):
                raise ValueError("请在扩展目录外指定 .qonicext 输出文件")
            with target.open("xb") as stream:
                stream.write(raw)
            print("已生成", target)
        print(f"{spec.id} {spec.version} · {spec.display_name} · {spec.author or '未声明'}")
        print(f"格式 1 · API {spec.api_version} · SDK ≥ {spec.contracts.sdk} · 宿主 ≥ {spec.min_host_version}")
        print("入口", spec.entry, "· 权限", ", ".join(sorted(spec.capabilities)) or "无")
        print("必需依赖", dict(spec.dependencies), "· 可选依赖", dict(spec.optional_dependencies))
        print("请求能力", list(spec.contracts.capabilities), "· 服务依赖", list(spec.contracts.consumes))
        if adapter := spec.protected_source:
            print("受保护来源声明", adapter.source, "· 运行组件", ", ".join(sorted(adapter.runtime)) or "无")
            print("专用权限", ", ".join(sorted(adapter.permissions)) or "无")
        print(f"完整性通过 · {len(spec.files)} 项 · 清单 SHA-256 {package.digest}")
        print("签名有效 · 公钥 SHA-256 " + package.publisher if package.publisher else "未签名")
        print("官方身份与实际依赖由播放器确认。完整性检查无法保证代码安全。")
        return 0
    except FileExistsError:
        message = "目标文件或目录已存在，请换用新名称"
    except OSError as exc:
        filename = Path(exc.filename).name if exc.filename else ""
        message = f"{filename} 文件读写失败 ({exc.errno})，请检查位置和权限"
    except (ValueError, RecursionError) as exc:
        message = str(exc) or "内容异常"
    print(f"{args.command} 失败 · {message}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
