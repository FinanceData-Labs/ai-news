#!/usr/bin/env python3
"""FinanceData AI News — Resend 이메일 요약 발송 스크립트 (v0.1)

지정한 호(posts/*.md)를 모바일 친화 HTML 이메일 요약본으로 만들어
`dist/emails/<issue>.html` 에 미리보기를 저장하고, 필요할 때만 Resend로 보낸다.

모드 (--mode):
  preview  (기본)  이메일 HTML만 생성. 네트워크 호출 없음.  (--dry-run 과 동일)
  draft            Resend Broadcasts에 초안 생성. 발송하지 않음.
                   → RESEND_API_KEY, RESEND_AUDIENCE_ID, SENDER_EMAIL 필요
  send             Resend Broadcasts로 만들어 즉시 전체 발송. 되돌릴 수 없음.
                   → --confirm-send 를 함께 지정해야 실행되며, status=published 인 호만 보낸다.

환경변수:
  RESEND_API_KEY       Resend API 키 (Secret)
  RESEND_AUDIENCE_ID   Resend Segment ID (2025-11에 Audience → Segment로 개칭, 같은 ID)
  SENDER_EMAIL         예: 이승준 · FinanceData <plusjune@financedata.kr>

예:
  python3 scripts/send_resend.py --file posts/2026-12-29-001.md
  python3 scripts/send_resend.py --file posts/2026-12-29-001.md --mode preview
  python3 scripts/send_resend.py --file posts/2026-12-29-001.md --mode draft
  python3 scripts/send_resend.py --file posts/2026-12-29-001.md --mode send --confirm-send
"""
from __future__ import annotations

import argparse
import html
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import build as site  # noqa: E402  (같은 폴더의 build.py 재사용)

API_BASE = "https://api.resend.com"
EMAIL_DIR = Path("emails")
UNSUBSCRIBE_VAR = "{{{RESEND_UNSUBSCRIBE_URL}}}"

FONT_SANS = "Arial, 'Apple SD Gothic Neo', 'Malgun Gothic', 'Noto Sans KR', sans-serif"
FONT_SERIF = "Georgia, 'Nanum Myeongjo', 'AppleMyeongjo', serif"


def e(value: str) -> str:
    return html.escape(str(value), quote=True)


def email_subject(post: site.Post) -> str:
    return post.email_subject or f"제 {post.issue}호 — {post.title}"


def build_email_html(post: site.Post) -> str:
    """모바일 친화 HTML 이메일 요약본 (인라인 CSS, 600px 테이블 레이아웃)."""
    subject = email_subject(post)
    url = post.url
    intro = post.intro or "오늘의 핵심만 먼저 보내드립니다. 전체 내용과 원문 링크는 아래 버튼에서 웹으로 편하게 읽어 보세요."
    preheader = post.subtitle or post.title

    bullets_html = ""
    if post.summary:
        lis = "\n".join(
            f'                    <li style="margin:0 0 8px 0;font-family:{FONT_SANS};font-size:15px;'
            f'line-height:1.7;color:#14181f;">{e(item)}</li>'
            for item in post.summary
        )
        bullets_html = f"""
          <tr>
            <td style="padding:20px 28px 0 28px;">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
                     style="background-color:#eaf1f7;border-left:4px solid #0b3d6b;border-radius:0 8px 8px 0;">
                <tr>
                  <td style="padding:16px 20px 10px 20px;">
                    <p style="margin:0 0 8px 0;font-family:{FONT_SANS};font-size:11px;font-weight:700;letter-spacing:2px;color:#0b3d6b;">핵심 {len(post.summary)}줄</p>
                    <ol style="margin:0;padding:0 0 0 18px;color:#14181f;">
{lis}
                    </ol>
                  </td>
                </tr>
              </table>
            </td>
          </tr>"""

    subtitle_html = ""
    if post.subtitle:
        subtitle_html = (
            f'\n            <p style="margin:10px 0 0 0;font-family:{FONT_SANS};font-size:15px;'
            f'line-height:1.65;color:#3b4250;">{e(post.subtitle)}</p>'
        )

    badge = site.STATUS_LABEL.get(post.status, "")
    badge_html = (
        f' &nbsp;<span style="display:inline-block;padding:1px 8px;border:1px solid #9a742f;'
        f'border-radius:999px;font-size:10px;font-weight:700;letter-spacing:1px;color:#9a742f;'
        f'background-color:#fbf4e4;">{e(badge)}</span>'
        if badge
        else ""
    )

    year = post.date.year

    return f"""<!doctype html>
<html lang="ko" xmlns="http://www.w3.org/1999/xhtml">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<title>{e(subject)}</title>
</head>
<body style="margin:0;padding:0;background-color:#f4f5f7;">
  <div style="display:none;font-size:1px;line-height:1px;max-height:0;max-width:0;opacity:0;overflow:hidden;mso-hide:all;">{e(preheader)}</div>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#f4f5f7;">
    <tr>
      <td align="center" style="padding:24px 12px;">
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"
               style="max-width:600px;background-color:#ffffff;border:1px solid #e4e2dc;border-radius:10px;">
          <tr>
            <td style="padding:22px 28px 0 28px;">
              <p style="margin:0;font-family:{FONT_SERIF};font-size:18px;font-weight:700;color:#0b3d6b;">FinanceData AI News</p>
              <p style="margin:6px 0 0 0;font-family:{FONT_SANS};font-size:12px;letter-spacing:1.5px;color:#6a7280;">제 {e(post.issue)}호 &nbsp;·&nbsp; {e(post.date_ko)}{badge_html}</p>
            </td>
          </tr>
          <tr>
            <td style="padding:16px 28px 0 28px;">
              <h1 style="margin:0;font-family:{FONT_SERIF};font-size:24px;line-height:1.35;font-weight:700;color:#14181f;">{e(post.title)}</h1>{subtitle_html}
            </td>
          </tr>
          <tr>
            <td style="padding:18px 28px 0 28px;">
              <p style="margin:0;font-family:{FONT_SANS};font-size:15px;line-height:1.7;color:#14181f;">{e(intro)}</p>
            </td>
          </tr>{bullets_html}
          <tr>
            <td align="center" style="padding:26px 28px 0 28px;">
              <a href="{e(url)}" style="display:inline-block;background-color:#0b3d6b;color:#ffffff;text-decoration:none;font-family:{FONT_SANS};font-size:15px;font-weight:700;padding:14px 28px;border-radius:8px;">웹에서 전체 내용 읽기 →</a>
            </td>
          </tr>
          <tr>
            <td align="center" style="padding:10px 28px 0 28px;">
              <p style="margin:0;font-family:{FONT_SANS};font-size:12px;line-height:1.6;color:#6a7280;word-break:break-all;">버튼이 열리지 않으면 이 주소를 브라우저에 붙여넣으세요.<br><a href="{e(url)}" style="color:#0b3d6b;">{e(url)}</a></p>
            </td>
          </tr>
          <tr>
            <td style="padding:22px 28px 24px 28px;">
              <hr style="border:0;border-top:1px solid #e4e2dc;margin:0 0 14px 0;">
              <p style="margin:0 0 8px 0;font-family:{FONT_SANS};font-size:12px;line-height:1.6;color:#6a7280;">이 메일은 ai-news.financedata.kr 뉴스레터를 구독 신청하신 분께 발송되었습니다. 구독자 정보(이메일·이름)는 Resend에만 저장되며 GitHub 리포지토리에는 저장되지 않습니다.</p>
              <p style="margin:0;font-family:{FONT_SANS};font-size:12px;line-height:1.6;color:#6a7280;">
                <a href="{UNSUBSCRIBE_VAR}" style="color:#6a7280;text-decoration:underline;">수신거부</a>
                &nbsp;·&nbsp; © {year} FinanceData Labs &nbsp;·&nbsp; 정보 제공 목적의 요약이며 투자 자문이 아닙니다.
              </p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""


def build_email_text(post: site.Post) -> str:
    """플레인 텍스트 대체본 (이메일 클라이언트 호환 + Broadcasts API의 text 필드)."""
    lines = [f"FinanceData AI News — 제 {post.issue}호 ({post.iso_date})", "", post.title]
    if post.subtitle:
        lines += ["", post.subtitle]
    lines += ["", post.intro or "오늘의 핵심만 먼저 보내드립니다. 전체 내용은 아래 주소에서 웹으로 읽어 보세요."]
    if post.summary:
        lines += ["", f"핵심 {len(post.summary)}줄"]
        lines += [f"{i}. {item}" for i, item in enumerate(post.summary, 1)]
    lines += [
        "",
        f"웹에서 전체 내용 보기: {post.url}",
        "",
        "—",
        "이 메일은 ai-news.financedata.kr 뉴스레터 구독자에게 발송되었습니다.",
        "구독자 정보는 Resend에만 저장되며 GitHub 리포지토리에는 저장되지 않습니다.",
        f"수신거부: {UNSUBSCRIBE_VAR}",
    ]
    return "\n".join(lines) + "\n"


def resend_request(method: str, path: str, payload: dict, api_key: str, timeout: int = 30) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        API_BASE + path,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "financedata-ai-news/0.1",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            try:
                return resp.status, json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                return resp.status, {"raw": raw}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            parsed = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            parsed = {"raw": raw}
        return exc.code, parsed
    except urllib.error.URLError as exc:
        return 0, {"error": f"네트워크 오류: {exc.reason}"}


def require_env() -> dict | None:
    names = ("RESEND_API_KEY", "RESEND_AUDIENCE_ID", "SENDER_EMAIL")
    values = {n: os.environ.get(n, "").strip() for n in names}
    missing = [n for n, v in values.items() if not v]
    if missing:
        sys.stderr.write(
            "[email] 오류: 환경변수가 없습니다 → " + ", ".join(missing) + "\n"
            "        (GitHub Actions에서는 Settings → Secrets and variables → Actions 에 등록하세요. "
            "docs/SETUP_CHECKLIST.md 참고)\n"
        )
        return None
    return values


def resolve_post_path(file_arg: str) -> Path:
    path = Path(file_arg)
    if not path.is_absolute():
        path = ROOT / path
    path = path.resolve()
    posts_dir = (ROOT / "posts").resolve()
    if not str(path).startswith(str(posts_dir) + os.sep) or path.suffix.lower() != ".md":
        raise ValueError(f"발송 대상은 posts/ 폴더 안의 .md 파일이어야 합니다: {file_arg}")
    if not path.exists():
        raise FileNotFoundError(f"파일이 없습니다: {path}")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="FinanceData AI News — Resend 이메일 요약 발송")
    parser.add_argument("--file", required=True, help="대상 호 파일 (예: posts/2026-12-29-001.md)")
    parser.add_argument(
        "--mode",
        choices=("preview", "draft", "send"),
        default="preview",
        help="preview(기본·HTML만) | draft(Resend 초안) | send(실제 전체 발송, --confirm-send 필요)",
    )
    parser.add_argument("--dry-run", action="store_true", help="안전모드 강제: --mode 대신 preview로만 실행")
    parser.add_argument("--confirm-send", action="store_true", help="--mode send 실행을 명시적으로 확인")
    parser.add_argument("--allow-unpublished", action="store_true", help="status가 published가 아닌 호도 send 허용")
    parser.add_argument("--out", default=str(ROOT / "dist"), help="미리보기 출력 폴더 (기본 dist/)")
    args = parser.parse_args(argv)

    mode = "preview" if args.dry_run else args.mode
    if args.dry_run and args.mode != "preview":
        print(f"[email] --dry-run 이 지정되어 preview 모드로 실행합니다 (요청 모드: {args.mode}).")

    try:
        post_path = resolve_post_path(args.file)
        post = site.load_post(post_path)
    except (ValueError, FileNotFoundError) as exc:
        sys.stderr.write(f"[email] 오류: {exc}\n")
        return 1

    subject = email_subject(post)
    html_doc = build_email_html(post)
    text_doc = build_email_text(post)

    # 미리보기는 모든 모드에서 항상 저장한다.
    email_dir = Path(args.out) / EMAIL_DIR
    email_dir.mkdir(parents=True, exist_ok=True)
    html_path = email_dir / f"{post.issue}.html"
    text_path = email_dir / f"{post.issue}.txt"
    html_path.write_text(html_doc, encoding="utf-8")
    text_path.write_text(text_doc, encoding="utf-8")

    print(f"[email] 대상: {post.filename}  제 {post.issue}호  {post.iso_date}  (status={post.status})")
    print(f"[email] 제목: {subject}")
    print(f"[email] 상세 링크: {post.url}")
    print(f"[email] 미리보기 저장: {html_path}")
    print(f"[email] 텍스트 저장:   {text_path}")

    if mode == "preview":
        print("[email] preview 모드 — 네트워크 호출 없음. Resend로 아무것도 보내지 않았습니다.")
        return 0

    env = require_env()
    if env is None:
        return 2

    payload = {
        "name": f"AI News 제 {post.issue}호 ({post.iso_date})",
        "segment_id": env["RESEND_AUDIENCE_ID"],  # 구 환경의 audience_id와 같은 값 (Resend가 Segment로 개칭)
        "from": env["SENDER_EMAIL"],
        "subject": subject,
        "html": html_doc,
        "text": text_doc,
    }
    if post.subtitle:
        payload["preview_text"] = post.subtitle[:140]

    if mode == "draft":
        status, data = resend_request("POST", "/broadcasts", payload, env["RESEND_API_KEY"])
        if 200 <= status < 300:
            print(f"[email] Resend 초안(broadcast) 생성 완료 — id: {data.get('id', '(응답 없음)')}")
            print("[email] 발송되지 않았습니다. Resend 대시보드 → Broadcasts에서 내용을 확인한 뒤 보내세요.")
            return 0
        sys.stderr.write(f"[email] Resend 오류 (HTTP {status}): {json.dumps(data, ensure_ascii=False)}\n")
        return 3

    # mode == "send"
    if not args.confirm_send:
        sys.stderr.write(
            "[email] send 모드는 되돌릴 수 없는 전체 발송입니다. --confirm-send 를 함께 지정해야 실행합니다.\n"
        )
        return 2
    if post.status != "published" and not args.allow_unpublished:
        sys.stderr.write(
            f"[email] 이 호는 status={post.status} 이므로 전체 발송을 막았습니다. "
            "검수·배포를 마치고 status: published 로 바꾸거나, 정말 필요하면 --allow-unpublished 를 추가하세요.\n"
        )
        return 2

    payload["send"] = True
    status, data = resend_request("POST", "/broadcasts", payload, env["RESEND_API_KEY"])
    if 200 <= status < 300:
        print(f"[email] 발송 요청 완료 — broadcast id: {data.get('id', '(응답 없음)')}")
        print("[email] Resend 대시보드 → Broadcasts에서 전송 상태를 확인하세요.")
        return 0
    sys.stderr.write(f"[email] Resend 오류 (HTTP {status}): {json.dumps(data, ensure_ascii=False)}\n")
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
