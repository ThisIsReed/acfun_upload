import argparse
import sys
from pathlib import Path

import requests

from . import AcFun
from .acfun import MAX_PARTS
from ._windows_credential import read_account


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="用 Windows 凭据管理器中的 AcFunUpload 账号提交视频稿件。",
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("video", nargs="?", type=Path, help="单视频文件路径")
    source.add_argument("--part", metavar=("VIDEO", "TITLE"), nargs=2, action="append",
                        help="按顺序添加分 P，可重复指定")
    parser.add_argument("--cover", type=Path, required=True, help="封面图片路径")
    parser.add_argument("--title", required=True, help="稿件标题")
    parser.add_argument("--channel-id", type=int, required=True, help="投稿分区 ID")
    parser.add_argument("--description", default="", help="稿件简介")
    parser.add_argument("--tag", action="append", default=[], help="标签，可重复指定")
    parser.add_argument("--creation-type", type=int, choices=(1, 3), default=1,
                        help="创作类型，1 为转载，3 为原创")
    parser.add_argument("--source-url", default="", help="转载来源链接")
    args = parser.parse_args(argv)

    parts = [(Path(path), title) for path, title in (args.part or [])]
    if len(parts) > MAX_PARTS:
        parser.error(f"每个稿件最多支持 {MAX_PARTS} 个分 P")
    video_paths = [path for path, _ in parts] if parts else [args.video]
    for path in video_paths + [args.cover]:
        if not path.is_file():
            parser.error(f"找不到文件 {path}")

    metadata = {
        "title": args.title,
        "channel_id": args.channel_id,
        "cover": str(args.cover),
        "desc": args.description,
        "tags": args.tag,
        "creation_type": args.creation_type,
        "originalLinkUrl": args.source_url,
    }
    try:
        acfun = AcFun()
        acfun.login(*read_account())
        if parts:
            acfun.create_multipart_douga(parts, **metadata)
        else:
            acfun.create_douga(file_path=str(args.video), **metadata)
    except requests.RequestException as error:
        status = f"（HTTP {error.response.status_code}）" if error.response is not None else ""
        print(f"AcFun 网络请求或响应解析失败{status}", file=sys.stderr)
        return 1
    except (OSError, RuntimeError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
