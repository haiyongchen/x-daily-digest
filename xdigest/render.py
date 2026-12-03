"""Single-file HTML ranking.

No external CSS, JavaScript, fonts, or images. Strings that come from
the inbox or the config title are escaped. The dated subtitle is used
only when the window was supplied as a real start/end pair.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from html import escape

from xdigest.config import Config
from xdigest.links import safe_href
from xdigest.models import RankedSkill
from xdigest.rank import Window

HEADER_FALLBACK = "Grok Bot 热门技能"
SUBTITLE_DEFAULT = "近7天｜上海时区。根据X上近期分享的Grok Bot技能与可添加模板整理，按相关帖文互动排序。"
EMPTY_STATE = "近7天暂无符合条件的公开分享记录。"
FOOTER = (
    "来源：X公开帖及其中的技能或模板分享信息。互动数据按页面可取得的字段统计；"
    "同一技能相关帖文合并排序。互动反映帖子表现，不代表安装量或实际使用人数。"
)

_CSS = """
:root {
  color-scheme: light;
  --bg-page: #F6F5F1;
  --bg-card: #FFFFFF;
  --text-primary: #111827;
  --text-secondary: #374151;
  --text-muted: #6B7280;
  --accent-primary: #1D4ED8;
  --accent-hover: #1E40AF;
  --accent-soft: #EFF6FF;
  --border-subtle: #E5E4DE;
  --border-strong: #D1CFC7;
  --metric-text: #4B5563;
}
*, *::before, *::after { box-sizing: border-box; }
html { font-size: 16px; -webkit-text-size-adjust: 100%; }
body {
  margin: 0;
  background: var(--bg-page);
  color: var(--text-primary);
  font-family: "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans CJK SC", "Source Han Sans SC", "WenQuanYi Micro Hei", sans-serif;
  line-height: 1.65;
  letter-spacing: 0.01em;
}
.digest-shell {
  max-width: 680px;
  margin: 0 auto;
  padding: 20px 16px 48px;
}
.masthead {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-top: 4px solid var(--text-primary);
  border-radius: 10px;
  padding: 20px 20px 16px;
  margin-bottom: 16px;
}
.masthead-top { margin-bottom: 10px; }
.edition-tag {
  display: inline-block;
  font-size: 12px;
  font-weight: 600;
  color: var(--accent-primary);
  background: var(--accent-soft);
  padding: 2px 8px;
  border-radius: 4px;
  letter-spacing: 0.04em;
}
.masthead-title {
  margin: 0 0 6px;
  font-size: 26px;
  font-weight: 700;
  line-height: 1.3;
  letter-spacing: -0.01em;
  overflow-wrap: break-word;
  line-break: strict;
}
.masthead-meta {
  margin: 0;
  font-size: 14px;
  line-height: 1.65;
  color: var(--text-secondary);
  overflow-wrap: break-word;
  line-break: strict;
}
.item-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.brief-card {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  padding: 16px 18px;
}
.card-head {
  display: flex;
  align-items: baseline;
  gap: 10px;
  margin: 0 0 8px;
}
.rank {
  flex: none;
  min-width: 1.6em;
  font-size: 13px;
  font-weight: 700;
  line-height: 1.4;
  color: var(--accent-primary);
  font-variant-numeric: tabular-nums;
}
.brief-title {
  margin: 0;
  flex: 1;
  font-size: 17px;
  font-weight: 600;
  line-height: 1.45;
  overflow-wrap: break-word;
  line-break: strict;
}
.example-tag {
  flex: none;
  font-size: 12px;
  font-weight: 500;
  line-height: 1.4;
  color: var(--text-muted);
}
.brief-summary {
  margin: 0 0 14px;
  font-size: 15px;
  font-weight: 400;
  line-height: 1.7;
  color: var(--text-secondary);
  overflow-wrap: break-word;
  line-break: strict;
}
.brief-meta {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-top: 10px;
  border-top: 1px dashed var(--border-subtle);
  font-size: 13px;
  line-height: 1.4;
}
.author-row { margin: 0; }
.author-label { color: var(--text-muted); }
.author-name {
  font-weight: 600;
  color: var(--text-primary);
}
.author-handle {
  margin-left: 6px;
  color: var(--text-muted);
  font-size: 12.5px;
}
.score-line {
  margin: 0;
  color: var(--metric-text);
  font-variant-numeric: tabular-nums;
}
.score-line strong {
  font-weight: 600;
  color: var(--metric-text);
}
.engagement-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 12px;
  margin: 0;
  padding: 0;
  list-style: none;
  color: var(--metric-text);
  font-variant-numeric: tabular-nums;
}
.engagement-item { display: inline-flex; align-items: baseline; gap: 4px; }
.metric-label { color: var(--text-muted); font-size: 12px; }
.metric-value { font-weight: 600; color: var(--metric-text); font-size: 13px; }
.link-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
  margin: 0;
}
.link-item { color: var(--text-muted); }
a {
  color: var(--accent-primary);
  font-weight: 500;
  text-decoration: none;
  border-bottom: 1px solid transparent;
}
a:hover { color: var(--accent-hover); border-bottom-color: var(--accent-hover); }
a:focus-visible {
  color: var(--accent-hover);
  outline: 2px solid var(--accent-primary);
  outline-offset: 2px;
}
.empty {
  margin: 0;
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  padding: 20px 18px;
  color: var(--text-secondary);
  font-size: 15px;
  line-height: 1.7;
}
.digest-footer {
  margin-top: 32px;
  padding-top: 16px;
  border-top: 1px solid var(--border-strong);
  text-align: center;
  font-size: 12.5px;
  line-height: 1.6;
  color: var(--text-muted);
}
.digest-footer p { margin: 0; }
@media (min-width: 640px) {
  .digest-shell { padding: 32px 24px 64px; }
  .masthead { padding: 24px 26px 18px; }
  .masthead-title { font-size: 28px; }
  .brief-card { padding: 18px 22px; }
}
@media print {
  body { background: #fff; }
  .brief-card { break-inside: avoid; }
}
""".strip()


@dataclass(frozen=True)
class RenderedPage:
    html: str
    selected: int


def render_ranking(skills: list[RankedSkill], config: Config, window: Window) -> RenderedPage:
    title = config.title.strip() or HEADER_FALLBACK
    parts = [
        "<!DOCTYPE html>",
        '<html lang="zh-CN">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta name="color-scheme" content="light">',
        f"<title>{_e(title)}</title>",
        "<style>",
        _CSS,
        "</style>",
        "</head>",
        "<body>",
        '<div class="digest-shell">',
        _masthead(title, window),
        "<main>",
        _body(skills),
        "</main>",
        _footer(),
        "</div>",
        "</body>",
        "</html>",
        "",
    ]
    return RenderedPage("\n".join(parts), len(skills))


def subtitle_for(window: Window) -> str:
    if not window.explicit:
        return SUBTITLE_DEFAULT
    start = _format_day(window.start_date)
    end = _format_day(window.end_date)
    return f"统计周期：{start}至{end}（上海时区，近7天）"


def _masthead(title: str, window: Window) -> str:
    return "\n".join(
        [
            '<header class="masthead">',
            '<div class="masthead-top"><span class="edition-tag">Top 10</span></div>',
            f'<h1 class="masthead-title">{_e(title)}</h1>',
            f'<p class="masthead-meta">{_e(subtitle_for(window))}</p>',
            "</header>",
        ]
    )


def _body(skills: list[RankedSkill]) -> str:
    if not skills:
        return f'<p class="empty">{_e(EMPTY_STATE)}</p>'
    rows = ['<ol class="item-list">']
    rows.extend(_card(skill, index) for index, skill in enumerate(skills, start=1))
    rows.append("</ol>")
    return "\n".join(rows)


def _card(skill: RankedSkill, rank: int) -> str:
    head = [
        '<li class="brief-card">',
        '<div class="card-head">',
        f'<span class="rank">{rank}</span>',
        f'<h2 class="brief-title">{_e(skill.name)}</h2>',
    ]
    if skill.example:
        head.append('<span class="example-tag">示例</span>')
    head.append("</div>")
    if skill.blurb:
        head.append(f'<p class="brief-summary">{_e(skill.blurb)}</p>')
    head.append('<div class="brief-meta">')
    author = _author_row(skill)
    if author:
        head.append(author)
    head.append(
        f'<p class="score-line">互动：<strong class="metric-value">{_e(_format_number(skill.score))}</strong></p>'
    )
    head.append(_metrics(skill))
    links = _links(skill)
    if links:
        head.append(links)
    head.extend(["</div>", "</li>"])
    return "\n".join(head)


def _author_row(skill: RankedSkill) -> str:
    name = skill.author.strip()
    handle = skill.username.strip().lstrip("@")
    if not name and not handle:
        return ""
    parts = ['<p class="author-row"><span class="author-label">作者：</span>']
    if name:
        parts.append(f'<span class="author-name">{_e(name)}</span>')
    if handle:
        parts.append(f'<span class="author-handle">@{_e(handle)}</span>')
    parts.append("</p>")
    return "".join(parts)


def _metrics(skill: RankedSkill) -> str:
    pairs = [
        ("赞", skill.like_count),
        ("转发", skill.repost_count),
        ("评论", skill.reply_count),
        ("引用", skill.quote_count),
    ]
    items = [
        '<ul class="engagement-list" aria-label="互动数据">',
    ]
    for label, value in pairs:
        items.append(
            '<li class="engagement-item">'
            f'<span class="metric-label">{label}</span>'
            f'<span class="metric-value">{_e(_format_number(value))}</span>'
            "</li>"
        )
    if skill.bookmark_count is not None:
        items.append(
            '<li class="engagement-item">'
            '<span class="metric-label">收藏</span>'
            f'<span class="metric-value">{_e(_format_number(skill.bookmark_count))}</span>'
            "</li>"
        )
    items.append("</ul>")
    return "".join(items)


def _links(skill: RankedSkill) -> str:
    parts: list[str] = []
    post_href = safe_href(skill.post_url)
    if post_href:
        parts.append(
            '<span class="link-item">原帖：'
            f'<a class="source-link" href="{_e(post_href)}" target="_blank" rel="noopener noreferrer">查看原帖</a>'
            "</span>"
        )
    share_href = safe_href(skill.share_url, allow_grokbot=True) if skill.share_label else None
    if share_href and skill.share_label in {"添加技能", "查看模板"}:
        parts.append(
            '<span class="link-item">分享：'
            f'<a class="source-link" href="{_e(share_href)}" target="_blank" rel="noopener noreferrer">{skill.share_label}</a>'
            "</span>"
        )
    if not parts:
        return ""
    return '<p class="link-row">' + "".join(parts) + "</p>"


def _footer() -> str:
    return "\n".join(
        [
            '<footer class="digest-footer">',
            f"<p>{_e(FOOTER)}</p>",
            "</footer>",
        ]
    )


def _format_day(day: date) -> str:
    return f"{day.year}年{day.month}月{day.day}日"


def _format_number(value: float) -> str:
    rounded = round(float(value), 2)
    if abs(rounded - round(rounded)) < 1e-9:
        return str(int(round(rounded)))
    return f"{rounded:.2f}".rstrip("0").rstrip(".")


def _e(value: str) -> str:
    return escape(value, quote=True)
