"""Skill names and blurbs.

A name is the inbox ``skill_name`` when that field is present. Otherwise
it is a label at the start of the post (``技能：…`` / ``模板：…``).
A blurb is a fixed excerpt of the same post. No language model is called,
and no name, feature, or count is added.
"""

from __future__ import annotations

import re
import unicodedata

MAX_BLURB = 120

# Longer labels must stay before the shorter ones they contain.
_LABEL_RE = re.compile(
    r"(技能名称|模板名称|技能名|模板名|分享技能|分享模板|技能|模板)"
    r"\s*[:：]\s*"
    r"([^\s\n。！？!?，,#＃：:]{1,40})"
)
_GREETING_RE = re.compile(
    r"^(?:大家好|各位好|你好|您好|嗨|hi|hello|分享一下|分享一个|推荐一个|安利一个|安利)"
    r"[！!\s，,。~～]*",
    re.IGNORECASE,
)
_HYPE_RE = re.compile(
    r"^(?:震惊|重磅|炸裂|刷屏|刚刚|独家|突发|紧急|据悉|据报道|绝绝子|yyds|破防|全网热议)"
    r"[！!\s：:，,。]*",
    re.IGNORECASE,
)
_URL_RE = re.compile(r"(?:https?://|grokbot://)\S+", re.IGNORECASE)
_HASHTAG_RE = re.compile(r"#[^\s#＃]+#?")
_SENTENCE_END = "。！？!?"
_NAME_PUNCT = "「」\"'“”‘’"


def clean_text(text: str) -> str:
    """Drop URLs, hashtags, emoji, and a leading hype label."""
    without_urls = _URL_RE.sub(" ", text)
    without_tags = _HASHTAG_RE.sub(" ", without_urls)
    kept: list[str] = []
    for char in without_tags:
        if _is_emoji(char) or unicodedata.category(char) == "Cf":
            continue
        kept.append(char)
    collapsed = re.sub(r"[ \t]+\n", "\n", "".join(kept))
    collapsed = re.sub(r"[ \t]{2,}", " ", collapsed)
    collapsed = re.sub(r"\n{2,}", "\n", collapsed).strip()
    return _strip_repeating(_HYPE_RE, collapsed)


def skill_name_from_text(text: str) -> tuple[str, str]:
    """Return ``(name, kind)`` when the post opens with an explicit label.

    ``kind`` is ``skill``, ``template``, or ``""`` when there is no label.
    The name keeps the spelling used in the post.
    """
    current = _strip_repeating(_GREETING_RE, clean_text(text))
    match = _LABEL_RE.match(current)
    if not match:
        return "", ""
    name = usable_name(match.group(2))
    if not name:
        return "", ""
    kind = "template" if "模板" in match.group(1) else "skill"
    return name, kind


def blurb_for(text: str, name: str) -> str:
    """Return a descriptive excerpt, or ``""`` when the post has none."""
    current = _strip_repeating(_GREETING_RE, clean_text(text))
    current = _strip_leading_label(current)
    current = _strip_repeating(_GREETING_RE, current)
    current = _strip_leading_name(current, name)
    current = current.strip()
    if not current:
        return ""
    if name and _compact(current) == _compact(name):
        return ""
    return _take_excerpt(current)


def usable_name(name: str) -> str:
    cleaned = name.strip().strip(_NAME_PUNCT).strip()
    if not cleaned:
        return ""
    if not any(char.isalnum() or "\u4e00" <= char <= "\u9fff" for char in cleaned):
        return ""
    return cleaned


def _strip_leading_label(text: str) -> str:
    match = _LABEL_RE.match(text.strip())
    if not match:
        return text.strip()
    rest = text.strip()[match.end() :]
    return rest.lstrip(" \t\n：:，,。！？!?")


def _strip_leading_name(text: str, name: str) -> str:
    if not name:
        return text
    current = text.strip()
    if not current.startswith(name):
        return current
    return current[len(name) :].lstrip(" \t\n：:，,。！？!?-—")


def _take_excerpt(text: str) -> str:
    sentences = _sentences(text)
    if not sentences:
        return ""
    chosen: list[str] = []
    total = 0
    for sentence in sentences:
        if len(chosen) >= 2:
            break
        if chosen and total + len(sentence) > MAX_BLURB:
            break
        if not chosen and len(sentence) > MAX_BLURB:
            return _clip_clause(sentence)
        chosen.append(sentence)
        total += len(sentence)
    return "".join(chosen).strip()


def _sentences(text: str) -> list[str]:
    parts: list[str] = []
    start = 0
    for index, char in enumerate(text):
        if char in _SENTENCE_END:
            piece = text[start : index + 1].strip()
            if piece:
                parts.append(piece)
            start = index + 1
    tail = text[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def _clip_clause(sentence: str) -> str:
    window = sentence[:MAX_BLURB]
    for mark in ("；", ";", "，", ","):
        position = window.rfind(mark)
        if position >= 8:
            return window[:position].rstrip()
    return ""


def _strip_repeating(pattern: re.Pattern[str], text: str) -> str:
    current = text.strip()
    for _ in range(3):
        updated = pattern.sub("", current, count=1).strip()
        if not updated or updated == current:
            break
        current = updated
    return current


def _compact(text: str) -> str:
    return re.sub(r"\s+", "", text.casefold())


def _is_emoji(char: str) -> bool:
    code = ord(char)
    return 0x1F300 <= code <= 0x1FAFF or 0x2600 <= code <= 0x27BF or code in {0xFE0F, 0x200D}
