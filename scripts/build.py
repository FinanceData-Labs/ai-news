#!/usr/bin/env python3
"""FinanceData AI News — 정적 사이트 빌더 (v0.1)

posts/*.md  →  dist/  (GitHub Pages 배포용)

  dist/CNAME
  dist/.nojekyll
  dist/index.html                 홈(최신 호 강조 + 아카이브 + 구독 폼)
  dist/issues/<issue>/index.html  개별 호 상세 페이지
  dist/rss.xml                    RSS 2.0 피드
  dist/assets/style.css           스타일시트 (assets/style.css 복사)
  dist/assets/subscribe.js        구독 폼 스크립트 (assets/subscribe.js 복사)

사용법:
    python3 scripts/build.py
    WORKER_ENDPOINT="https://ai-news-subscribe.xxx.workers.dev" python3 scripts/build.py
"""
from __future__ import annotations

import argparse
import html
import os
import re
import shutil
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path

try:
    import markdown as md_lib
except ImportError:  # pragma: no cover
    sys.stderr.write(
        "오류: 'markdown' 패키지가 필요합니다. 먼저 `pip install -r requirements.txt` 를 실행하세요.\n"
    )
    raise SystemExit(1)

ROOT = Path(__file__).resolve().parent.parent

# ── 사이트 설정 ──────────────────────────────────────────────────────────
SITE_URL = "https://ai-news.financedata.kr"
CUSTOM_DOMAIN = "ai-news.financedata.kr"
SITE_TITLE = "FinanceData AI News"
SITE_TAGLINE = "금융·AI 실무자를 위한 일간 브리핑"
SITE_DESCRIPTION = (
    "금융권 AI 규제·감독 동향, 실무 적용 포인트, 바로 써볼 수 있는 오픈소스·도구를 "
    "매일 아침 세 갈래로 정리하는 일간 뉴스레터."
)
SITE_AUTHOR = "FinanceData Labs"
# Resend Contacts에 저장하는 구독 API(Cloudflare Worker) 기본 주소 — 플레이스홀더.
# 실제 주소는 WORKER_ENDPOINT 환경변수(또는 --worker-endpoint)로 주입한다.
WORKER_PLACEHOLDER = "https://ai-news-subscribe.YOUR_SUBDOMAIN.workers.dev/subscribe"

KST = timezone(timedelta(hours=9))
PUBLIC_STATUSES = {"published", "sample"}  # 초안(draft)·검수중(review)은 빌드에서 제외
STATUS_LABEL = {"sample": "샘플", "published": "", "review": "검수중", "draft": "초안"}

WEEKDAYS_KO = ["월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일"]

FAVICON = (
    "data:image/svg+xml,"
    "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E"
    "%3Crect width='64' height='64' rx='12' fill='%230b3d6b'/%3E"
    "%3Ctext x='32' y='44' font-family='Georgia,serif' font-size='36' font-weight='700' "
    "text-anchor='middle' fill='%23ffffff'%3EN%3C/text%3E%3C/svg%3E"
)


# ── frontmatter 파서 (외부 YAML 라이브러리 없이 최소 문법만 지원) ─────────────
def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def split_frontmatter(text: str) -> tuple[dict, str]:
    """'---' 로 감싼 frontmatter를 dict로, 나머지를 본문으로 돌려준다.

    지원: `key: value`, `key: [a, b]`, 그리고 `key:` 아래의 `  - item` 목록.
    """
    text = text.lstrip("\ufeff")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        return {}, text

    data: dict = {}
    current_key: str | None = None
    for raw in lines[1:end]:
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        stripped = raw.strip()
        if raw[0] in (" ", "\t") and stripped.startswith("- "):
            if current_key is not None and isinstance(data.get(current_key), list):
                data[current_key].append(_unquote(stripped[2:]))
            continue
        if ":" in raw:
            key, value = raw.split(":", 1)
            key, value = key.strip(), value.strip()
            current_key = key
            if value == "":
                data[key] = []
            elif value.startswith("[") and value.endswith("]"):
                inner = value[1:-1].strip()
                data[key] = [_unquote(x) for x in inner.split(",") if x.strip()] if inner else []
            else:
                data[key] = _unquote(value)
    body = "\n".join(lines[end + 1 :]).lstrip("\n")
    return data, body


@dataclass
class Post:
    issue: str
    date: date
    title: str
    subtitle: str = ""
    summary: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    status: str = "draft"
    intro: str = ""
    email_subject: str = ""
    published_at: datetime | None = None
    body_md: str = ""
    body_html: str = ""
    path: Path | None = None
    filename: str = ""

    @property
    def date_ko(self) -> str:
        return f"{self.date.year}년 {self.date.month}월 {self.date.day}일 {WEEKDAYS_KO[self.date.weekday()]}"

    @property
    def date_dot(self) -> str:
        return f"{self.date.year}.{self.date.month:02d}.{self.date.day:02d}"

    @property
    def iso_date(self) -> str:
        return self.date.isoformat()

    @property
    def rel_url(self) -> str:
        return f"issues/{self.issue}/"

    @property
    def url(self) -> str:
        return f"{SITE_URL}/issues/{self.issue}/"

    def pub_datetime(self) -> datetime:
        if self.published_at is not None:
            return self.published_at
        return datetime(self.date.year, self.date.month, self.date.day, 8, 0, tzinfo=KST)


def load_post(path: Path) -> Post:
    text = path.read_text(encoding="utf-8")
    fm, body = split_frontmatter(text)

    m = re.search(r"-(\d+)$", path.stem)
    issue_raw = str(fm.get("issue", "")).strip() or (m.group(1) if m else "")
    if issue_raw.isdigit():
        issue = issue_raw.zfill(3)
    else:
        issue = issue_raw.strip()
    if not issue:
        raise ValueError(f"{path.name}: issue(호 번호)를 정할 수 없습니다.")

    date_raw = str(fm.get("date", "")).strip()
    if not date_raw and re.match(r"^\d{4}-\d{2}-\d{2}", path.stem):
        date_raw = path.stem[:10]
    if not date_raw:
        raise ValueError(f"{path.name}: date(발행일, YYYY-MM-DD)가 필요합니다.")
    post_date = date.fromisoformat(date_raw)

    title = str(fm.get("title", "")).strip()
    if not title:
        raise ValueError(f"{path.name}: title이 필요합니다.")

    def _as_list(value) -> list[str]:
        if isinstance(value, list):
            return [str(v).strip() for v in value if str(v).strip()]
        if isinstance(value, str) and value.strip():
            return [value.strip()]
        return []

    published_at = None
    if fm.get("published_at"):
        try:
            published_at = datetime.fromisoformat(str(fm["published_at"]).strip())
            if published_at.tzinfo is None:
                published_at = published_at.replace(tzinfo=KST)
        except ValueError:
            published_at = None

    body_html = md_lib.markdown(body, extensions=["extra", "sane_lists"])

    return Post(
        issue=issue,
        date=post_date,
        title=title,
        subtitle=str(fm.get("subtitle", "")).strip(),
        summary=_as_list(fm.get("summary_bullets")),
        tags=_as_list(fm.get("tags")),
        status=str(fm.get("status", "draft")).strip().lower() or "draft",
        intro=str(fm.get("intro", "")).strip(),
        email_subject=str(fm.get("email_subject", "")).strip(),
        published_at=published_at,
        body_md=body,
        body_html=body_html,
        path=path,
        filename=path.name,
    )


# ── 공통 HTML 조각 ───────────────────────────────────────────────────────
def e(value: str) -> str:
    return html.escape(str(value), quote=True)


def is_placeholder_endpoint(endpoint: str) -> bool:
    return (not endpoint) or ("YOUR_SUBDOMAIN" in endpoint)


def subscribe_form(endpoint: str) -> str:
    placeholder_note = ""
    if is_placeholder_endpoint(endpoint):
        placeholder_note = (
            '<p class="form-warn">구독 API(<code>WORKER_ENDPOINT</code>)가 아직 연결되지 않았습니다. '
            "로컬 미리보기에서는 구독 버튼이 동작하지 않으며, 배포 전 "
            "<code>docs/SETUP_CHECKLIST.md</code>의 3단계를 마치면 활성화됩니다.</p>"
        )
    return f"""
<form class="subscribe-form" data-endpoint="{e(endpoint)}" novalidate>
  <div class="form-row">
    <label class="sr-only" for="sub-email">이메일 주소</label>
    <input id="sub-email" name="email" type="email" inputmode="email" autocomplete="email"
           placeholder="이메일 주소" maxlength="320" required>
    <label class="sr-only" for="sub-name">이름 (선택)</label>
    <input id="sub-name" name="name" type="text" autocomplete="given-name"
           placeholder="이름 (선택)" maxlength="80">
  </div>
  <div class="hp-field" aria-hidden="true">
    <label for="sub-hp">회사명 (비워 두세요)</label>
    <input id="sub-hp" name="hp" type="text" tabindex="-1" autocomplete="off">
  </div>
  <button type="submit">구독하기</button>
  <p class="form-msg" role="status" aria-live="polite"></p>
</form>
<p class="form-note">구독자 이메일·이름은 Resend에만 저장되며, GitHub 리포지토리에는 저장되지 않습니다.
언제든 메일 하단의 링크로 수신거부할 수 있습니다.</p>
{placeholder_note}
"""


def page_shell(*, title: str, description: str, canonical: str, rel_root: str, body: str) -> str:
    """rel_root: dist 루트 기준 상대 경로('' 또는 '../../') — 커스텀 도메인 전에도 동작하도록 상대 경로 사용."""
    year = datetime.now(KST).year
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<link rel="canonical" href="{e(canonical)}">
<link rel="icon" href="{FAVICON}">
<link rel="alternate" type="application/rss+xml" title="{e(SITE_TITLE)} RSS" href="{rel_root}rss.xml">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{e(SITE_TITLE)}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(description)}">
<meta property="og:url" content="{e(canonical)}">
<meta name="twitter:card" content="summary">
<link rel="stylesheet" href="{rel_root}assets/style.css">
<script src="{rel_root}assets/subscribe.js" defer></script>
</head>
<body>
<a class="skip-link" href="#main">본문으로 건너뛰기</a>
<header class="masthead">
  <div class="wrap masthead-inner">
    <a class="brand" href="{rel_root}index.html" aria-label="{e(SITE_TITLE)} 홈">
      <span class="brand-mark" aria-hidden="true">N</span>
      <span class="brand-name">FinanceData <em>AI News</em></span>
    </a>
    <nav class="masthead-nav" aria-label="주요 메뉴">
      <a href="{rel_root}index.html#archive">아카이브</a>
      <a href="{rel_root}index.html#subscribe">구독</a>
      <a href="{rel_root}rss.xml">RSS</a>
    </nav>
  </div>
</header>
{body}
<footer class="site-footer">
  <div class="wrap footer-inner">
    <p class="footer-brand">{e(SITE_TITLE)} <span class="footer-sep">·</span> {e(SITE_TAGLINE)}</p>
    <p class="footer-note"><a href="{rel_root}rss.xml">RSS 피드</a> <span class="footer-sep">·</span>
      <a href="https://github.com/FinanceData-Labs/ai-news">GitHub</a></p>
    <p class="footer-legal">© {year} {e(SITE_AUTHOR)}. 본 뉴스레터는 정보 제공 목적의 요약이며 투자 자문이 아닙니다.
    구독자 정보(이메일·이름)는 Resend에만 저장되며 이 사이트와 GitHub 리포지토리에는 저장되지 않습니다.</p>
  </div>
</footer>
</body>
</html>
"""


# ── 페이지 생성 ──────────────────────────────────────────────────────────
def render_bullets(items: list[str], css_class: str = "bullets") -> str:
    if not items:
        return ""
    lis = "\n".join(f"      <li>{e(item)}</li>" for item in items)
    return f'<ul class="{css_class}">\n{lis}\n    </ul>'


def status_badge(post: Post) -> str:
    label = STATUS_LABEL.get(post.status, "")
    if not label:
        return ""
    css = "sample" if post.status == "sample" else "other"
    return f'<span class="badge badge-{css}">{e(label)}</span>'


def render_index(posts: list[Post], endpoint: str) -> str:
    """posts: 최신순 정렬."""
    latest = posts[0]
    rest = posts[1:]

    latest_html = f"""
  <section class="latest wrap" id="latest" aria-labelledby="latest-label">
    <div class="section-head">
      <h2 class="section-kicker" id="latest-label">최신 호</h2>
      <span class="section-rule" aria-hidden="true"></span>
    </div>
    <article class="latest-card">
      <div class="issue-meta">
        <span class="issue-chip">No. {e(latest.issue)}</span>
        <time datetime="{latest.iso_date}">{e(latest.date_ko)}</time>
        {status_badge(latest)}
      </div>
      <h3 class="latest-title"><a href="{latest.rel_url}">{e(latest.title)}</a></h3>
      <p class="latest-subtitle">{e(latest.subtitle)}</p>
      {render_bullets(latest.summary)}
      <p class="latest-cta"><a class="btn" href="{latest.rel_url}">전체 내용 읽기 <span aria-hidden="true">→</span></a></p>
    </article>
  </section>
"""

    if rest:
        items = []
        for p in rest:
            items.append(
                f"""      <li class="issue-item">
        <a href="{p.rel_url}">
          <span class="issue-no">{e(p.issue)}</span>
          <span class="issue-body">
            <time datetime="{p.iso_date}">{e(p.date_dot)}</time>
            <span class="issue-title">{e(p.title)}</span>
          </span>
          <span class="issue-arrow" aria-hidden="true">→</span>
        </a>
      </li>"""
            )
        archive_html = f"""    <ol class="issue-list">
{chr(10).join(items)}
    </ol>"""
    else:
        archive_html = """    <p class="empty-note">아직 지난 호가 없습니다. 다음 호가 발행되면 이곳에 차곡차곡 쌓입니다.</p>"""

    body = f"""
<main id="main">
  <section class="hero">
    <div class="wrap hero-inner">
      <p class="eyebrow">매일 아침 <span aria-hidden="true">·</span> 일간 뉴스레터</p>
      <h1>금융·AI 실무자를 위한<br>일간 브리핑</h1>
      <p class="lede">{e(SITE_DESCRIPTION)}</p>
      <div class="subscribe-block" id="subscribe">
        {subscribe_form(endpoint)}
      </div>
    </div>
  </section>
{latest_html}
  <section class="archive wrap" id="archive" aria-labelledby="archive-label">
    <div class="section-head">
      <h2 class="section-kicker" id="archive-label">지난 호</h2>
      <span class="section-rule" aria-hidden="true"></span>
    </div>
{archive_html}
  </section>

  <section class="about wrap" id="about" aria-labelledby="about-label">
    <div class="section-head">
      <h2 class="section-kicker" id="about-label">이 뉴스레터는</h2>
      <span class="section-rule" aria-hidden="true"></span>
    </div>
    <div class="about-grid">
      <div class="about-card">
        <p class="about-no">01</p>
        <h3>규제·감독 동향</h3>
        <p>금융당국의 AI 가이드라인, 입법·감독 방향, 국제 규범 변화를 내부통제·모델 검증 체크포인트로 바꿔 정리합니다.</p>
      </div>
      <div class="about-card">
        <p class="about-no">02</p>
        <h3>실무 적용 포인트</h3>
        <p>심사·리스크·고객지원 등 업무별 AI 활용 사례와 실패 사례에서, 바로 적용할 설계 관점과 주의점을 뽑습니다.</p>
      </div>
      <div class="about-card">
        <p class="about-no">03</p>
        <h3>오픈소스·도구</h3>
        <p>금융 데이터·에이전트·평가(eval) 관련 오픈소스와 도구 릴리스를 한 줄 소개와 함께 전합니다.</p>
      </div>
    </div>
  </section>
</main>
"""
    return page_shell(
        title=f"{SITE_TITLE} — {SITE_TAGLINE}",
        description=SITE_DESCRIPTION,
        canonical=f"{SITE_URL}/",
        rel_root="",
        body=body,
    )


def render_issue(post: Post, newer: Post | None, older: Post | None, endpoint: str) -> str:
    rel_root = "../../"
    nav_parts = []
    if older is not None:
        nav_parts.append(
            f'<a class="nav-prev" href="../{e(older.issue)}/"><span class="nav-dir">← 이전 호</span>'
            f'<span class="nav-title">No. {e(older.issue)} · {e(older.title)}</span></a>'
        )
    else:
        nav_parts.append('<span class="nav-empty"></span>')
    if newer is not None:
        nav_parts.append(
            f'<a class="nav-next" href="../{e(newer.issue)}/"><span class="nav-dir">다음 호 →</span>'
            f'<span class="nav-title">No. {e(newer.issue)} · {e(newer.title)}</span></a>'
        )
    else:
        nav_parts.append(
            '<a class="nav-next" href="../../index.html"><span class="nav-dir">최신 호입니다</span>'
            '<span class="nav-title">아카이브로 돌아가기 →</span></a>'
        )

    tags_html = ""
    if post.tags:
        tags_html = (
            '<ul class="tags" aria-label="태그">'
            + "".join(f"<li>#{e(t.lstrip('#'))}</li>" for t in post.tags)
            + "</ul>"
        )

    summary_html = ""
    if post.summary:
        lis = "\n".join(f"        <li>{e(item)}</li>" for item in post.summary)
        summary_html = f"""
    <aside class="summary-box" aria-labelledby="summary-label">
      <p class="summary-label" id="summary-label">핵심 {len(post.summary)}줄</p>
      <ol>
{lis}
      </ol>
    </aside>"""

    body = f"""
<nav class="breadcrumb wrap" aria-label="위치">
  <a href="../../index.html"><span aria-hidden="true">←</span> 아카이브</a>
</nav>
<main id="main" class="wrap issue-page">
  <article class="issue">
    <header class="issue-head">
      <p class="eyebrow">제 {e(post.issue)}호 <span aria-hidden="true">·</span>
        <time datetime="{post.iso_date}">{e(post.date_ko)}</time> {status_badge(post)}</p>
      <h1>{e(post.title)}</h1>
      <p class="subtitle">{e(post.subtitle)}</p>{summary_html}
    </header>
    <div class="prose">
{post.body_html}
    </div>
    <footer class="issue-foot">
      {tags_html}
      <nav class="issue-nav" aria-label="다른 호">
        {nav_parts[0]}
        {nav_parts[1]}
      </nav>
    </footer>
  </article>

  <section class="subscribe-block issue-subscribe" id="subscribe" aria-labelledby="subscribe-label">
    <h2 id="subscribe-label">이 브리핑을 매일 아침 받아보세요</h2>
    <p>이메일 주소만 남기면 다음 호부터 핵심 3줄 요약과 함께 보내드립니다.</p>
    {subscribe_form(endpoint)}
  </section>
</main>
"""
    return page_shell(
        title=f"제 {post.issue}호 · {post.title} — {SITE_TITLE}",
        description=post.subtitle or SITE_DESCRIPTION,
        canonical=post.url,
        rel_root=rel_root,
        body=body,
    )


def render_rss(posts: list[Post]) -> str:
    """posts: 최신순."""
    items = []
    for p in posts:
        desc_bits = []
        if p.subtitle:
            desc_bits.append(f"<p>{e(p.subtitle)}</p>")
        if p.summary:
            desc_bits.append("<ul>" + "".join(f"<li>{e(b)}</li>" for b in p.summary) + "</ul>")
        description_html = "".join(desc_bits) or e(SITE_DESCRIPTION)
        categories = "".join(f"\n      <category>{e(t.lstrip('#'))}</category>" for t in p.tags)
        items.append(
            f"""    <item>
      <title>{e(p.title)}</title>
      <link>{e(p.url)}</link>
      <guid isPermaLink="true">{e(p.url)}</guid>
      <pubDate>{format_datetime(p.pub_datetime())}</pubDate>
      <description>{e(description_html)}</description>{categories}
    </item>"""
        )
    last_build = format_datetime(posts[0].pub_datetime()) if posts else format_datetime(datetime.now(KST))
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{e(SITE_TITLE)} — {e(SITE_TAGLINE)}</title>
    <link>{e(SITE_URL)}/</link>
    <atom:link href="{e(SITE_URL)}/rss.xml" rel="self" type="application/rss+xml"/>
    <description>{e(SITE_DESCRIPTION)}</description>
    <language>ko</language>
    <lastBuildDate>{last_build}</lastBuildDate>
    <generator>FinanceData AI News build.py</generator>
{chr(10).join(items)}
  </channel>
</rss>
"""


# ── 빌드 ─────────────────────────────────────────────────────────────────
def build(posts_dir: Path, out_dir: Path, assets_dir: Path, endpoint: str, quiet: bool = False) -> dict:
    post_files = sorted(posts_dir.glob("*.md"))
    posts: list[Post] = []
    skipped: list[tuple[str, str]] = []
    for path in post_files:
        post = load_post(path)
        if post.status not in PUBLIC_STATUSES:
            skipped.append((path.name, post.status))
            continue
        posts.append(post)

    # 같은 호 번호 중복 방지
    seen: dict[str, str] = {}
    for p in posts:
        if p.issue in seen:
            raise ValueError(f"호 번호 중복: {p.issue} ({seen[p.issue]} / {p.filename})")
        seen[p.issue] = p.filename

    # 최신순 정렬 (날짜 → 호 번호)
    posts.sort(key=lambda p: (p.date, p.issue), reverse=True)

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    (out_dir / "issues").mkdir()
    (out_dir / "assets").mkdir()

    # CNAME / .nojekyll
    (out_dir / "CNAME").write_text(CUSTOM_DOMAIN + "\n", encoding="utf-8")
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")

    # 정적 자산 복사
    for name in ("style.css", "subscribe.js"):
        src = assets_dir / name
        if not src.exists():
            raise FileNotFoundError(f"정적 자산 누락: {src}")
        shutil.copyfile(src, out_dir / "assets" / name)

    # 개별 호 페이지 (chronological 순서로 이웃 계산)
    chrono = list(reversed(posts))  # 오래된 → 최신
    for i, p in enumerate(chrono):
        older = chrono[i - 1] if i > 0 else None
        newer = chrono[i + 1] if i + 1 < len(chrono) else None
        issue_dir = out_dir / "issues" / p.issue
        issue_dir.mkdir(parents=True, exist_ok=True)
        (issue_dir / "index.html").write_text(render_issue(p, newer, older, endpoint), encoding="utf-8")

    # 홈
    if posts:
        (out_dir / "index.html").write_text(render_index(posts, endpoint), encoding="utf-8")
    else:
        empty = '<main id="main" class="wrap issue-page"><p class="empty-note">아직 발행된 호가 없습니다.</p></main>'
        (out_dir / "index.html").write_text(
            page_shell(title=f"{SITE_TITLE} — {SITE_TAGLINE}", description=SITE_DESCRIPTION,
                       canonical=f"{SITE_URL}/", rel_root="", body=empty),
            encoding="utf-8",
        )

    # RSS
    (out_dir / "rss.xml").write_text(render_rss(posts), encoding="utf-8")

    if not quiet:
        print(f"[build] {len(posts)}개 호 → {out_dir}")
        for p in posts:
            print(f"  - {p.filename}  #{p.issue}  [{p.status}]  {p.title}")
        for name, status in skipped:
            print(f"  · 건너뜀: {name} (status={status})")
        if is_placeholder_endpoint(endpoint):
            print(f"  · WORKER_ENDPOINT 미설정 → 플레이스홀더 사용: {WORKER_PLACEHOLDER}")
        else:
            print(f"  · WORKER_ENDPOINT = {endpoint}")
    return {"posts": posts, "skipped": skipped}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="FinanceData AI News 정적 사이트 빌더")
    parser.add_argument("--posts", default=str(ROOT / "posts"), help="원고 폴더 (기본 posts/)")
    parser.add_argument("--out", default=str(ROOT / "dist"), help="출력 폴더 (기본 dist/)")
    parser.add_argument("--assets", default=str(ROOT / "assets"), help="정적 자산 폴더 (기본 assets/)")
    parser.add_argument("--worker-endpoint", default=None, help="구독 API 주소 (미지정 시 WORKER_ENDPOINT 환경변수)")
    args = parser.parse_args(argv)

    endpoint = args.worker_endpoint if args.worker_endpoint is not None else os.environ.get("WORKER_ENDPOINT", "")
    endpoint = (endpoint or "").strip() or WORKER_PLACEHOLDER

    try:
        build(Path(args.posts), Path(args.out), Path(args.assets), endpoint)
    except (ValueError, FileNotFoundError) as exc:
        sys.stderr.write(f"[build] 오류: {exc}\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
