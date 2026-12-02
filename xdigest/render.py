"""Single-file HTML digest.

No external CSS, JavaScript, or fonts. Every string that comes from the
inbox, the config note, or the publication title is escaped.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from html import escape
from urllib.parse import urlsplit

from xdigest.columns import COLUMNS, SECTION_IDS
from xdigest.config import Config
from xdigest.copy import title_and_lead
from xdigest.models import Item, Media

WEEKDAYS = "一二三四五六日"

_CSS = """
:root {
  color-scheme: light;
  --page: #F6F5F1;
  --card: #ffffff;
  --ink: #1c1b19;
  --ink-soft: #3a3834;
  --muted: #5e584f;
  --line: #e4e0d6;
  --cobalt: #1e4ed8;
  --shadow: 0 1px 0 rgba(28, 27, 25, 0.04);
  --serif: "Iowan Old Style", Palatino, "Palatino Linotype", Georgia, "Songti SC", "STSong", "PMingLiU", "Noto Serif CJK SC", "Source Han Serif SC", "WenQuanYi Micro Hei", "Droid Sans Fallback", serif;
  --sans: "Avenir Next", "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC", "Source Han Sans SC", "Microsoft YaHei", "WenQuanYi Micro Hei", "Droid Sans Fallback", sans-serif;
}
* { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; }
body {
  margin: 0;
  background: var(--page);
  color: var(--ink);
  font-family: var(--serif);
  font-size: 17px;
  line-height: 1.55;
}
.sheet {
  max-width: 680px;
  margin: 0 auto;
  padding: 28px 20px calc(56px + env(safe-area-inset-bottom));
}
.masthead {
  padding-bottom: 20px;
  border-bottom: 1px solid var(--ink);
}
.accent {
  width: 44px;
  height: 3px;
  background: var(--cobalt);
  margin: 0 0 16px;
}
.brand {
  margin: 0;
  font-family: var(--sans);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.18em;
  text-transform: uppercase;
  color: var(--cobalt);
}
h1 {
  margin: 10px 0 0;
  font-size: 32px;
  line-height: 1.15;
  font-weight: 600;
  letter-spacing: -0.02em;
  text-wrap: balance;
}
.standfirst {
  margin: 12px 0 0;
  color: var(--ink-soft);
  font-size: 16px;
  line-height: 1.6;
}
.mast-meta {
  margin: 14px 0 0;
  font-family: var(--sans);
  font-size: 12px;
  letter-spacing: 0.02em;
  color: var(--muted);
}
.section { margin-top: 32px; }
.section-head {
  display: flex;
  align-items: baseline;
  gap: 10px;
  margin: 0 0 12px;
}
.section-index {
  font-family: var(--sans);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--cobalt);
}
h2 {
  margin: 0;
  font-size: 20px;
  line-height: 1.3;
  font-weight: 600;
  text-wrap: balance;
}
.section-count {
  margin-left: auto;
  font-family: var(--sans);
  font-size: 12px;
  color: var(--muted);
}
.card {
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 16px 16px 14px;
  margin: 0 0 12px;
  box-shadow: var(--shadow);
}
h3 {
  margin: 0;
  font-size: 18px;
  line-height: 1.35;
  font-weight: 600;
  text-wrap: balance;
}
.lead {
  margin: 8px 0 0;
  color: var(--ink-soft);
  font-size: 15.5px;
  line-height: 1.65;
}
.source, .meta, .media, .empty, .colophon {
  font-family: var(--sans);
}
.source {
  margin: 12px 0 0;
  font-size: 13px;
  line-height: 1.45;
}
.handle { color: var(--muted); margin-left: 6px; }
.meta {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 8px;
  margin: 6px 0 0;
  font-size: 12px;
  line-height: 1.5;
  color: var(--muted);
}
a { color: var(--cobalt); text-decoration-thickness: 1px; text-underline-offset: 2px; }
a:focus-visible { outline: 2px solid var(--cobalt); outline-offset: 2px; }
.media {
  margin: 10px 0 0;
  padding: 8px 10px;
  background: var(--page);
  border-radius: 8px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--ink-soft);
}
.media p { margin: 0; }
.media p + p { margin-top: 4px; }
.empty {
  margin: 0;
  color: var(--muted);
  font-size: 14px;
}
.colophon {
  margin-top: 36px;
  padding-top: 16px;
  border-top: 1px solid var(--line);
  font-size: 12px;
  line-height: 1.65;
  color: var(--muted);
}
.colophon p { margin: 0; }
.colophon p + p { margin-top: 6px; }
@media (min-width: 720px) {
  .sheet { padding: 48px 8px 80px; }
  h1 { font-size: 40px; }
  .card { padding: 18px 20px 16px; }
}
@media (max-width: 360px) {
  h1 { font-size: 28px; }
  .sheet { padding-left: 16px; padding-right: 16px; }
}
@media print {
  body { background: #fff; }
  .card { break-inside: avoid; box-shadow: none; }
}
""".strip()


@dataclass(frozen=True)
class RenderedDigest:
    html: str
    selected: int
    counts: dict[str, int]


def render_digest(
    items: list[Item],
    config: Config,
    day: date,
    *,
    generated_at: datetime,
    invalid_count: int = 0,
    drops: Counter[str] | None = None,
) -> RenderedDigest:
    grouped: dict[str, list[Item]] = {name: [] for name in COLUMNS}
    for item in items:
        grouped[item.topic].append(item)
    counts = {name: len(grouped[name]) for name in COLUMNS}
    parts = [
        "<!DOCTYPE html>",
        '<html lang="zh-CN">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta name="color-scheme" content="light">',
        f"<title>{_e(config.title)} · {_e(_format_day(day))}</title>",
        "<style>",
        _CSS,
        "</style>",
        "</head>",
        "<body>",
        '<main class="sheet">',
        _masthead(config, day, sum(counts.values())),
    ]
    for index, name in enumerate(COLUMNS, start=1):
        parts.append(_section(name, index, grouped[name]))
    parts.append(_footer(config, generated_at, invalid_count, drops or Counter()))
    parts.extend(["</main>", "</body>", "</html>", ""])
    return RenderedDigest("\n".join(parts), sum(counts.values()), counts)


def _masthead(config: Config, day: date, total: int) -> str:
    return "\n".join(
        [
            '<header class="masthead">',
            '<div class="accent"></div>',
            f'<p class="brand">{_e(config.title)}</p>',
            f"<h1>{_e(_format_day(day))}</h1>",
            '<p class="standfirst">科技与 AI、国内外要闻，以及当天被转开的讨论。'
            "标题和导语只摘自帖子原文，不补充原文里没有的事实。</p>",
            f'<p class="mast-meta">Asia/Shanghai · {_e(str(total))} 条</p>',
            "</header>",
        ]
    )


def _section(name: str, index: int, items: list[Item]) -> str:
    section_id = SECTION_IDS[name]
    rows = [
        f'<section class="section" id="{section_id}" data-column="{_e(name)}">',
        '<header class="section-head">',
        f'<span class="section-index">{index:02d}</span>',
        f"<h2>{_e(name)}</h2>",
        f'<span class="section-count">{len(items)} 条</span>',
        "</header>",
    ]
    if not items:
        rows.append('<p class="empty">这一栏今天没有留下条目。</p>')
    else:
        rows.extend(_card(item) for item in items)
    rows.append("</section>")
    return "\n".join(rows)


def _card(item: Item) -> str:
    title, lead = title_and_lead(item)
    href = _safe_href(item.url)
    author = _e(item.author)
    author_html = f'<a href="{_e(href)}" rel="noopener noreferrer">{author}</a>' if href else author
    original = f'<a href="{_e(href)}" rel="noopener noreferrer">原文</a>' if href else "原文链接已省略"
    rows = [
        '<article class="card">',
        f"<h3>{_e(title)}</h3>",
        f'<p class="lead">{_e(lead)}</p>',
        '<p class="source">'
        f"{author_html}"
        f'<span class="handle">@{_e(item.username)}</span>'
        "</p>",
        '<p class="meta">'
        f'<time datetime="{_e(item.created_at.isoformat())}">{_e(_format_stamp(item.created_at))}</time>'
        f"<span>赞 {item.like_count} · 转 {item.repost_count} · 评 {item.reply_count} · 引 {item.quote_count}</span>"
        f"<span>{original}</span>"
        "</p>",
    ]
    media = _media_block(item.media)
    if media:
        rows.append(media)
    rows.append("</article>")
    return "\n".join(rows)


def _media_block(media: tuple[Media, ...]) -> str:
    rows = []
    for entry in media:
        label = entry.alt or entry.type or "附件"
        href = _safe_href(entry.url)
        text = f"附图 · {_e(label)}"
        if href:
            text += f' · <a href="{_e(href)}" rel="noopener noreferrer">查看媒体</a>'
        rows.append(f"<p>{text}</p>")
    if not rows:
        return ""
    return '<div class="media">\n' + "\n".join(rows) + "\n</div>"


def _footer(
    config: Config,
    generated_at: datetime,
    invalid_count: int,
    drops: Counter[str],
) -> str:
    local = generated_at.astimezone(config.tz)
    stamp = f"{local.year}年{local.month}月{local.day}日 {local.hour:02d}:{local.minute:02d}"
    lines = ['<footer class="colophon">']
    if config.note:
        lines.append(f"<p>{_e(config.note)}</p>")
    lines.append(f"<p>生成于 {_e(stamp)}（Asia/Shanghai）。</p>")
    lines.append(
        "<p>按当天、去重和广告过滤后，依互动与时效选取条目。"
        "本页由本地 inbox 生成，没有请求 X 接口，也没有调用语言模型。</p>"
    )
    summary = (
        f"未写入版面：广告或垃圾 {drops.get('spam', 0)} · "
        f"重复 {drops.get('duplicate', 0)} · "
        f"非当日 {drops.get('window', 0)} · "
        f"栏目不符 {drops.get('topic', 0)} · "
        f"超出篇幅 {drops.get('cap', 0)} · "
        f"无法解析 {invalid_count}"
    )
    lines.append(f"<p>{_e(summary)}</p>")
    lines.append("</footer>")
    return "\n".join(lines)


def _format_day(day: date) -> str:
    return f"{day.year}年{day.month}月{day.day}日 · 星期{WEEKDAYS[day.weekday()]}"


def _format_stamp(moment: datetime) -> str:
    local = moment.astimezone(moment.tzinfo)
    return f"{local.month}月{local.day}日 {local.hour:02d}:{local.minute:02d}"


def _safe_href(url: str) -> str | None:
    raw = url.strip()
    parts = urlsplit(raw)
    if parts.scheme.lower() not in {"http", "https"} or not parts.netloc:
        return None
    if any(char in raw for char in ("\n", "\r", "\t")):
        return None
    return raw


def _e(value: str) -> str:
    return escape(value, quote=True)
