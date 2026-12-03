"""JSON config for one ranking run. Timezone is fixed to Asia/Shanghai."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

TIMEZONE_NAME = "Asia/Shanghai"
WINDOW_DAYS = 7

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


@dataclass(frozen=True)
class Weights:
    like: float = 1.0
    repost: float = 2.0
    reply: float = 1.5
    quote: float = 2.0
    bookmark: float = 1.0
    # Tie-break only. Not added to the score shown on the page.
    recency: float = 36.0


@dataclass(frozen=True)
class Config:
    timezone: str
    date: date | None
    window_start: date | None
    window_end: date | None
    title: str
    max_items: int
    weights: Weights
    spam_terms: tuple[str, ...]

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


def default_config() -> Config:
    return Config(
        timezone=TIMEZONE_NAME,
        date=None,
        window_start=None,
        window_end=None,
        title="Grok Bot 热门技能",
        max_items=10,
        weights=Weights(),
        spam_terms=DEFAULT_SPAM_TERMS,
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
        raise ConfigError("只支持时区 Asia/Shanghai")

    digest_date = base.date
    if "date" in payload and payload["date"] not in (None, ""):
        digest_date = _parse_date(payload["date"], "date")

    title = payload.get("title", base.title)
    if not isinstance(title, str) or not title.strip():
        raise ConfigError("title 必须是非空字符串")

    max_items = _positive_int(payload.get("max_items", base.max_items), "max_items")
    weights = _weights(payload.get("weights"))
    spam_terms = base.spam_terms
    if "spam_terms" in payload and payload["spam_terms"] is not None:
        raw_terms = payload["spam_terms"]
        if not isinstance(raw_terms, list) or not all(isinstance(term, str) and term.strip() for term in raw_terms):
            raise ConfigError("spam_terms 必须是非空字符串数组")
        spam_terms = tuple(term.strip() for term in raw_terms)

    return Config(
        timezone=TIMEZONE_NAME,
        date=digest_date,
        window_start=_optional_date(payload, "window_start"),
        window_end=_optional_date(payload, "window_end"),
        title=title.strip(),
        max_items=max_items,
        weights=weights,
        spam_terms=spam_terms,
    )


def _optional_date(payload: dict, field: str) -> date | None:
    if field not in payload or payload[field] in (None, ""):
        return None
    return _parse_date(payload[field], field)


def _parse_date(value: object, field: str) -> date:
    if not isinstance(value, str):
        raise ConfigError(f"{field} 必须是 YYYY-MM-DD 字符串")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ConfigError(f"{field} 必须是 YYYY-MM-DD") from exc


def _positive_int(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ConfigError(f"{label} 必须是大于等于 1 的整数")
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
        "bookmark": base.bookmark,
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
