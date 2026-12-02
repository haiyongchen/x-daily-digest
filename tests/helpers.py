from datetime import datetime
from zoneinfo import ZoneInfo

from xdigest.config import default_config
from xdigest.models import Item

TZ = ZoneInfo("Asia/Shanghai")


def item(**overrides) -> Item:
    base = dict(
        id="1",
        url="https://x.com/someone/status/1",
        author="纪衡",
        username="jiheng",
        text="样本帖子正文，足够长，用来通过过滤。",
        created_at=datetime(2026, 12, 2, 9, 0, tzinfo=TZ),
        like_count=10,
        repost_count=1,
        reply_count=1,
        quote_count=0,
        topic="科技与AI",
        media=(),
    )
    base.update(overrides)
    return Item(**base)


def config(**overrides):
    current = default_config()
    data = dict(
        timezone=current.timezone,
        date=current.date,
        title=current.title,
        min_items=current.min_items,
        max_items=current.max_items,
        column_targets=dict(current.column_targets),
        weights=current.weights,
        spam_terms=current.spam_terms,
        note=current.note,
    )
    data.update(overrides)
    from xdigest.config import Config

    return Config(**data)
