"""One command: config + inbox JSON → a single HTML file."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from xdigest.config import ConfigError, load_config
from xdigest.rank import digest_day, prepare
from xdigest.render import render_digest
from xdigest.source import InboxFileSource, SourceError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="xdigest",
        description="读取配置和本地 inbox JSON，筛出当天条目，写成单文件 HTML 日报。不访问 X 接口。",
    )
    parser.add_argument("--config", required=True, help="配置文件路径（JSON）")
    parser.add_argument("--inbox", required=True, help="inbox JSON 路径")
    parser.add_argument("--output", required=True, help="输出的 HTML 文件路径")
    parser.add_argument("--date", help="覆盖配置中的日期，格式 YYYY-MM-DD，按 Asia/Shanghai 的日历日")
    args = parser.parse_args(argv)

    try:
        config = load_config(Path(args.config))
        if args.date:
            from xdigest.config import config_from_dict

            config = config_from_dict(
                {
                    "timezone": config.timezone,
                    "date": args.date,
                    "title": config.title,
                    "min_items": config.min_items,
                    "max_items": config.max_items,
                    "column_targets": config.column_targets,
                    "weights": {
                        "like": config.weights.like,
                        "repost": config.weights.repost,
                        "reply": config.weights.reply,
                        "quote": config.weights.quote,
                        "recency": config.weights.recency,
                    },
                    "spam_terms": list(config.spam_terms),
                    "note": config.note,
                }
            )
        parsed = InboxFileSource(Path(args.inbox)).fetch()
    except (ConfigError, SourceError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    for message in parsed.errors:
        print(message, file=sys.stderr)

    generated_at = datetime.now(config.tz)
    day = digest_day(config, generated_at)
    selected, drops = prepare(parsed.items, config, day)
    rendered = render_digest(
        selected,
        config,
        day,
        generated_at=generated_at,
        invalid_count=len(parsed.errors),
        drops=drops,
    )

    output = Path(args.output)
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered.html, encoding="utf-8")
    except OSError as exc:
        print(f"无法写入 HTML：{output}（{exc}）", file=sys.stderr)
        return 2

    counts = "，".join(f"{name} {rendered.counts[name]}" for name in rendered.counts)
    print(f"已写入 {output}（{rendered.selected} 条：{counts}）")
    return 0
