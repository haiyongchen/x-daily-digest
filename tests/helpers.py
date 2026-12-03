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
        text="技能：样本技能。这是一条足够具体的技能说明。",
        created_at=datetime(2026, 12, 2, 12, 0, tzinfo=TZ),
        like_count=10,
        repost_count=1,
        reply_count=1,
        quote_count=0,
        bookmark_count=None,
        skill_name="样本技能",
        skill_url="https://x.ai/bot/sample",
        skill_kind="skill",
        example=False,
        media=(),
    )
    base.update(overrides)
    return Item(**base)


def config(**overrides):
    current = default_config()
    data = dict(
        timezone=current.timezone,
        date=current.date,
        window_start=current.window_start,
        window_end=current.window_end,
        title=current.title,
        max_items=current.max_items,
        weights=current.weights,
        spam_terms=current.spam_terms,
    )
    data.update(overrides)
    from xdigest.config import Config

    return Config(**data)
