"""JSON config for one digest run. Timezone is fixed to Asia/Shanghai."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

from xdigest.columns import COLUMNS

TIMEZONE_NAME = "Asia/Shanghai"

DEFAULT_SPAM_TERMS: tuple[str, ...] = (
    "优惠码",
    "折扣码",
    "限时优惠",
    "限时折扣",
    "加微信",
    "加v",
    "私信领取",
    "私信我",
    "转发抽奖",
    "关注抽奖",
    "免费领取",
    "带货",
    "广告合作",
    "商务合作",
    "推广链接",
    "点击购买",
    "下单立减",
    "giveaway",
    "airdrop",
    "promo code",
    "affiliate",
)

DEFAULT_TARGETS: dict[str, int] = {
    "科技与AI": 4,
    "国内外要闻": 4,
    "当天高互动讨论": 4,
}


@dataclass(frozen=True)
class Weights:
    like: float = 1.0
    repost: float = 2.0
    reply: float = 1.5
    quote: float = 2.0
    recency: float = 36.0


@dataclass(frozen=True)
class Config:
    timezone: str
    date: date | None
    title: str
    min_items: int
    max_items: int
    column_targets: dict[str, int]
    weights: Weights
    spam_terms: tuple[str, ...]
    note: str

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


def default_config() -> Config:
    return Config(
        timezone=TIMEZONE_NAME,
        date=None,
        title="X 日报",
        min_items=8,
        max_items=12,
        column_targets=dict(DEFAULT_TARGETS),
        weights=Weights(),
        spam_terms=DEFAULT_SPAM_TERMS,
        note="",
    )


class ConfigError(ValueError):
    """The config file is missing, unreadable, or invalid."""


def load_config(path: Path) -> Config:
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"无法读取配置：{path}") from exc
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"配置不是合法 JSON：{path}（{exc.msg}）") from exc
    if not isinstance(payload, dict):
        raise ConfigError("配置文件的顶层必须是 JSON 对象")
    return config_from_dict(payload)


def config_from_dict(payload: dict) -> Config:
    base = default_config()
    timezone = payload.get("timezone", TIMEZONE_NAME)
    if timezone != TIMEZONE_NAME:
        raise ConfigError("v1 只支持时区 Asia/Shanghai")

    digest_date = base.date
    if "date" in payload and payload["date"] not in (None, ""):
        digest_date = _parse_date(payload["date"])

    title = payload.get("title", base.title)
    if not isinstance(title, str) or not title.strip():
        raise ConfigError("title 必须是非空字符串")

    min_items = _nonneg_int(payload.get("min_items", base.min_items), "min_items")
    max_items = _nonneg_int(payload.get("max_items", base.max_items), "max_items")
    if min_items > max_items:
        raise ConfigError("min_items 不能大于 max_items")
    if max_items < 1:
        raise ConfigError("max_items 至少为 1")

    targets = dict(DEFAULT_TARGETS)
    if "column_targets" in payload and payload["column_targets"] is not None:
        raw_targets = payload["column_targets"]
        if not isinstance(raw_targets, dict):
            raise ConfigError("column_targets 必须是对象")
        for key, value in raw_targets.items():
            if key not in COLUMNS:
                raise ConfigError(f"未知栏目：{key}")
            targets[key] = _nonneg_int(value, f"column_targets.{key}")

    weights = _weights(payload.get("weights"))
    spam_terms = base.spam_terms
    if "spam_terms" in payload and payload["spam_terms"] is not None:
        raw_terms = payload["spam_terms"]
        if not isinstance(raw_terms, list) or not all(isinstance(t, str) and t.strip() for t in raw_terms):
            raise ConfigError("spam_terms 必须是非空字符串数组")
        spam_terms = tuple(t.strip() for t in raw_terms)

    note = payload.get("note", "")
    if note is None:
        note = ""
    if not isinstance(note, str):
        raise ConfigError("note 必须是字符串")

    return Config(
        timezone=TIMEZONE_NAME,
        date=digest_date,
        title=title.strip(),
        min_items=min_items,
        max_items=max_items,
        column_targets=targets,
        weights=weights,
        spam_terms=spam_terms,
        note=note.strip(),
    )


def _parse_date(value: object) -> date:
    if not isinstance(value, str):
        raise ConfigError("date 必须是 YYYY-MM-DD 字符串")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ConfigError("date 必须是 YYYY-MM-DD") from exc


def _nonneg_int(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ConfigError(f"{label} 必须是大于等于 0 的整数")
    return value


def _weights(value: object) -> Weights:
    base = Weights()
    if value is None:
        return base
    if not isinstance(value, dict):
        raise ConfigError("weights 必须是对象")
    data = {
        "like": base.like,
        "repost": base.repost,
        "reply": base.reply,
        "quote": base.quote,
        "recency": base.recency,
    }
    for key in data:
        if key not in value:
            continue
        raw = value[key]
        if isinstance(raw, bool) or not isinstance(raw, (int, float)) or raw < 0:
            raise ConfigError(f"weights.{key} 必须是大于等于 0 的数")
        data[key] = float(raw)
    return Weights(**data)
