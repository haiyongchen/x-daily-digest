"""One command: config + inbox JSON → a single HTML file."""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path

from xdigest.config import ConfigError, load_config
from xdigest.rank import WindowError, prepare, resolve_window
from xdigest.render import render_ranking
from xdigest.source import InboxFileSource, SourceError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="xdigest",
        description=(
            "读取配置和本地 inbox JSON，合并近7天的 Grok Bot 技能与模板分享，"
            "写成单文件 HTML 排行。不访问 X 接口，也不调用语言模型。"
        ),
    )
    parser.add_argument("--config", required=True, help="配置文件路径（JSON）")
    parser.add_argument("--inbox", required=True, help="inbox JSON 路径")
    parser.add_argument("--output", required=True, help="输出的 HTML 文件路径")
    parser.add_argument(
        "--date",
        help="把统计窗口的结束日改成这一天（YYYY-MM-DD，Asia/Shanghai）。只改过滤，页面不写推算出来的起止日期。",
    )
    args = parser.parse_args(argv)

    try:
        config = load_config(Path(args.config))
        if args.date:
            config = replace(config, date=_parse_date(args.date))
        parsed = InboxFileSource(Path(args.inbox)).fetch()
        generated_at = datetime.now(config.tz)
        window = resolve_window(
            config,
            inbox_start=parsed.window_start,
            inbox_end=parsed.window_end,
            now=generated_at,
            ignore_explicit=args.date is not None,
        )
    except (ConfigError, SourceError, WindowError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    for message in parsed.errors:
        print(message, file=sys.stderr)

    selected, _drops = prepare(parsed.items, config, window)
    rendered = render_ranking(selected, config, window)

    output = Path(args.output)
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered.html, encoding="utf-8")
    except OSError as exc:
        print(f"无法写入 HTML：{output}（{exc}）", file=sys.stderr)
        return 2

    print(
        f"已写入 {output}（{rendered.selected}条，"
        f"窗口{window.start_date.isoformat()}至{window.end_date.isoformat()}，Asia/Shanghai）"
    )
    return 0


def _parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ConfigError("date 必须是 YYYY-MM-DD") from exc
