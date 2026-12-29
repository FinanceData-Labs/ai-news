# ai-news-subscribe (Cloudflare Worker)

`ai-news.financedata.kr` 구독 폼의 **API 관문**입니다. `POST /subscribe`로 이메일을 받아
이메일 형식·출처를 검증한 뒤 **Resend Contacts**에 저장합니다. `RESEND_API_KEY`는 Worker의
Secret에만 있고 브라우저로 나가지 않습니다.

## 배포 (5줄)

```bash
cd worker
npx wrangler login
npx wrangler secret put RESEND_API_KEY
npx wrangler secret put RESEND_AUDIENCE_ID
npx wrangler deploy
```

배포 후 출력되는 `https://ai-news-subscribe.<your-subdomain>.workers.dev` 주소를
GitHub 리포지토리 **Variables**의 `WORKER_ENDPOINT`에 넣으면 사이트 구독 폼이 활성화됩니다.
(값 예: `https://ai-news-subscribe.xxxxx.workers.dev/subscribe`)

## 쪽지

- `RESEND_AUDIENCE_ID`는 Resend 대시보드의 **Segment ID**입니다. 2025년 11월 Resend가
  Audience를 Segment로 개칭했으며 ID는 그대로입니다.
- `ALLOWED_ORIGIN`은 `wrangler.toml`의 `[vars]`에서 바꿉니다 (기본 `https://ai-news.financedata.kr`).
  로컬 미리보기용으로 `http://localhost:8000`도 허용돼 있습니다.
- 응답: `200 {"ok":true}` · 이미 구독 중이면 `200 {"ok":true,"alreadySubscribed":true}` ·
  오류 `4xx/5xx {"ok":false,"error":"..."}`.
- 로컬 실행: `npx wrangler dev` → `http://localhost:8787/health`, `POST http://localhost:8787/subscribe`
- 구독자 이메일·이름은 응답과 로그에 남기지 않습니다.
