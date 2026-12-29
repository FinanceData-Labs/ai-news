# FinanceData AI News — v0.1 시제품

금융·AI 실무자를 위한 **일간 뉴스레터**의 발행 파이프라인입니다.
원고(Markdown)를 올리면 **GitHub Pages**에 상세 페이지·아카이브가 자동 배포되고,
**Resend**가 핵심 3줄 요약 이메일을 구독자에게 보냅니다. 구독 폼은 **Cloudflare Workers**가
받아 Resend Contacts에 저장합니다.

- 사이트(예정 도메인): <https://ai-news.financedata.kr> · 샘플 호: `/issues/001/` · RSS: `/rss.xml`
- 발행 주기: 일간 · 타깃: 금융·AI 실무자
- 첫 실행 전 1회 설정: [`docs/SETUP_CHECKLIST.md`](docs/SETUP_CHECKLIST.md)

## 구조 한 장

```
posts/*.md ──► scripts/build.py ──► dist/ ──► GitHub Pages ──► https://ai-news.financedata.kr
   │                                               ▲
   │                                               │ 상세 보기 링크(https://…/issues/<호>/)
   └──► scripts/send_resend.py ──► Resend ──► 구독자 이메일 (+ dist/emails/<호>.html 미리보기)
                                     ▲
웹 구독 폼 ──► Cloudflare Worker /subscribe ──┘  (Contacts 저장 · API 키는 Worker Secret에만)
```

| 구성요소 | 역할 | 무료 한도 |
| --- | --- | --- |
| GitHub Pages + Actions | 정적 사이트·아카이브 호스팅, 자동 빌드·배포 | 공개 리포 무료 |
| Resend | 구독자 DB 정본(Contacts/Segments) + 브로드캐스트 발송 | 구독자 1,000명까지 발송 무료 |
| Cloudflare Workers | 구독 폼 API 관문 (`POST /subscribe`) | 일 10만 요청 무료 |

**개인정보 원칙** — 구독자 이메일·이름은 **절대 GitHub에 저장하지 않습니다.** 정본은 Resend에만
있고, 리포지토리에는 API 키·발송 주소·구독자 명단 어느 것도 들어가지 않습니다.

## 폴더 구조

```
ai-news/
├── posts/
│   └── 2026-12-29-001.md        # 원고: YAML frontmatter + Markdown 본문
├── scripts/
│   ├── build.py                 # posts/*.md → dist/ 정적 사이트·RSS 빌더
│   └── send_resend.py           # 이메일 요약 HTML 생성 + Resend 초안/발송 (기본 preview)
├── assets/
│   ├── style.css                # 에디토리얼 톤 반응형 스타일 (dist/assets/로 복사)
│   └── subscribe.js             # 구독 폼 스크립트 (Worker 호출)
├── worker/
│   ├── index.js                 # Cloudflare Worker: POST /subscribe → Resend Contacts
│   ├── wrangler.toml            # Worker 설정 (시크릿 제외)
│   └── README.md                # 배포 5줄
├── .github/workflows/
│   ├── deploy.yml               # main 푸시 → build.py → GitHub Pages 배포
│   └── send-issue.yml           # 수동 실행(workflow_dispatch): preview | draft | send
├── docs/SETUP_CHECKLIST.md      # 1회 설정: DNS · Resend · Worker · Secrets
├── requirements.txt             # markdown (유일한 파이썬 의존성)
├── .env.example                 # 환경변수 이름 예시 (실제 값 아님)
└── README.md
```

## 원고 형식 (`posts/YYYY-MM-DD-NNN.md`)

```yaml
---
issue: "001"                 # 호 번호 (URL: /issues/001/)
date: 2026-12-29             # 발행일 (KST)
title: "제목"
subtitle: "한 줄 부제"
summary_bullets:             # 핵심 3줄 박스 (이메일 요약에도 그대로 들어감)
  - "..."
  - "..."
  - "..."
tags: [금융AI, 규제]
status: draft                # draft | review → 공개 빌드 제외 / published | sample → 공개
# 선택: intro(이메일 인트로), email_subject(메일 제목), published_at(RSS 시각)
---
본문 Markdown…
```

- `status`가 `draft`·`review`인 호는 사이트 빌드에서 빠지고, `send` 모드에서도 차단됩니다.
- 샘플 001호는 `status: sample`이라 사이트에는 올라가지만 **전체 발송은 막혀** 있습니다.

## 일간 발행 3단계 루틴

1. **작성·검수** — `posts/YYYY-MM-DD-NNN.md`를 `status: draft`로 커밋 → 검토 후 `published`로 변경.
   (다음 호 번호는 직전 호 + 1, 예: `002`)
2. **사이트 배포** — `main`에 푸시하면 `deploy.yml`이 자동으로 빌드·배포합니다.
   (Actions 탭 → *Deploy site* → *Run workflow*로 수동 재배포도 가능)
3. **이메일 발송** — Actions 탭 → *Send issue (manual)* → Run workflow:
   - `mode: preview` → 이메일 HTML을 artifact로 확인 (Resend 호출 없음)
   - `mode: draft` → Resend 대시보드 → Broadcasts에 초안 생성, 대시보드에서 미리보기·테스트
   - `mode: send` → 전체 발송 (되돌릴 수 없음, 확인 후에만)

## 로컬 미리보기

```bash
pip install -r requirements.txt

# 1) 정적 사이트 빌드 → dist/
python3 scripts/build.py
python3 -m http.server 8000 -d dist      # http://localhost:8000

# 2) 이메일 미리보기 → dist/emails/001.html (네트워크 호출 없음)
python3 scripts/send_resend.py --file posts/2026-12-29-001.md --mode preview
```

- 사이트의 구독 폼은 `WORKER_ENDPOINT`가 없으면 플레이스홀더 상태로 빌드되고, 그때는 버튼이
  동작하지 않는다고 안내합니다. Worker 배포 후 저장소 **Variables**에
  `WORKER_ENDPOINT`(예: `https://ai-news-subscribe.<subdomain>.workers.dev/subscribe`)를 넣으면
  다음 빌드부터 활성화됩니다.
- `send_resend.py`는 기본이 `preview`이고, `--dry-run`으로도 강제할 수 있습니다.
  `--mode draft`·`send`는 `RESEND_API_KEY`, `RESEND_AUDIENCE_ID`, `SENDER_EMAIL` 환경변수가
  모두 있을 때만 Resend를 호출합니다. `send`는 `--confirm-send`까지 있어야 실행됩니다.
- 발신 주소 예: `이승준 · FinanceData <plusjune@financedata.kr>` (Resend에 루트 도메인
  `financedata.kr` 인증 필요 — `docs/SETUP_CHECKLIST.md` 2단계).

## 문서

- [`docs/SETUP_CHECKLIST.md`](docs/SETUP_CHECKLIST.md) — 도메인 DNS · Resend · Worker · GitHub Secrets 1회 설정
- [`worker/README.md`](worker/README.md) — Worker 배포 명령
