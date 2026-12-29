# 1회 설정 체크리스트 — `ai-news.financedata.kr`

리포지토리(`FinanceData-Labs/ai-news`)와 GitHub Pages 소스(**GitHub Actions**)는 이미 켜져 있습니다.
아래 **3단계만 한 번** 하면 사이트 주소·구독 폼·이메일 발송이 모두 살아납니다.
DNS 변경·Resend 가입·실제 발송은 대표님(또는 도메인 관리자)이 직접 해 주세요.

> ⚠️ **주의** — API 키(`re_…`), 실제 구독자 이메일, 개인 발신 주소를 코드·문서·커밋에 절대 넣지 마세요.
> 키는 Resend 대시보드 → Cloudflare Worker Secret → GitHub Secrets 에만 저장합니다.

## 먼저, 지금 `financedata.kr` DNS 상태 (2026-12-29 확인)

| 항목 | 현재 값 | 건드릴지? |
| --- | --- | --- |
| 네임서버(NS) | `ns1.doregi.com` / `ns2.doregi.com` / `ns3.doregi.com` (도레지 `doregi.com`) | ❌ **변경 금지** — DNS 작업은 도레지 관리 화면에서 한다 |
| 루트 A (`@`) | `121.133.47.244` | ❌ 유지 |
| 루트 MX (`@`) | `10 ASPMX.daum.net`, `20 ALT.ASPMX.daum.net` (Daum 스마트워크 **기존 메일 수신**) | ❌ **절대 건드리지 말 것** |

> 🚫 **대원칙 — 추가만 하고, 기존 레코드는 수정·삭제하지 않는다.**
> 특히 루트 `@`의 MX(`ASPMX.daum.net`)와 네임서버는 그대로 둬야 기존 메일이 계속 받아집니다.
> Resend가 주는 MX 레코드는 호스트가 **`send`** 인 서브도메인용 레코드이며, 루트 `@` MX를 덮어쓰는
> 안내가 보이면 멈추고 확인하세요.

---

## 1단계 — 도레지 DNS에 `ai-news` CNAME 추가 · GitHub Pages 커스텀 도메인

**도레지닷컴(`doregi.com`) 로그인 → 도메인 관리 → `financedata.kr` → DNS 관리 → 레코드 추가**에서
아래 한 줄만 추가합니다. (호스트 칸이 뒤에 `.financedata.kr`을 자동으로 붙이면 `ai-news`만,
전체 이름을 요구하면 `ai-news.financedata.kr`로 입력)

| 위치 | 타입 | 호스트 | 값 | 비고 |
| --- | --- | --- | --- | --- |
| 도레지 DNS (financedata.kr) | `CNAME` | `ai-news` | `financedata-labs.github.io` | 사이트용. 기존 레코드는 그대로 |

GitHub 리포지토리 화면에서:

| 위치 | 설정 | 값 |
| --- | --- | --- |
| Settings → Pages → Custom domain | 도메인 입력 → **Save** | `ai-news.financedata.kr` |
| Settings → Pages | DNS 확인 후 **Enforce HTTPS** 체크 | — |

- 리포지토리의 `dist/CNAME`에도 같은 도메인이 들어가 빌드됩니다. Pages의 **Source**는
  `GitHub Actions`로 이미 설정되어 있습니다(직접 바꿀 필요 없음).
- 확인: `dig ai-news.financedata.kr CNAME +short` → `financedata-labs.github.io.`
  그다음 <https://ai-news.financedata.kr/> 접속. (DNS 전파·HTTPS 인증서 발급까지 수십 분 걸릴 수 있음)
- DNS 전파 전에도 <https://financedata-labs.github.io/ai-news/> 에서 미리 볼 수 있습니다.

## 2단계 — Resend에 루트 도메인 `financedata.kr` 인증 (발신: `plusjune@financedata.kr`)

발신 주소는 **`이승준 · FinanceData <plusjune@financedata.kr>`** 입니다. 그래서 Resend에는
사이트 주소(`ai-news.financedata.kr`)가 아니라 **루트 도메인 `financedata.kr`**을 등록합니다.

1. **도메인 추가** — Resend 대시보드 → *Domains* → **Add Domain** → `financedata.kr` → 리전 선택.
2. **DNS 레코드 추가** — Resend가 화면에 보여 주는 값을 **그대로 복사**해 도레지 DNS에 **추가**합니다.
   (아래는 형태 예시이며, 리전·계정에 따라 값이 다르니 대시보드 표시를 우선하세요. **전부 새 레코드 추가**이고
   기존 루트 A·루트 MX·NS는 바꾸지 않습니다.)

   | 용도 | 타입 | 호스트(예) | 값(예) | 주의 |
   | --- | --- | --- | --- | --- |
   | DKIM | `TXT` | `resend._domainkey` | `p=…` (Resend가 준 값 전체) | `resend._domainkey.financedata.kr` |
   | 반송(SPF) MX | `MX` | `send` | `feedback-smtp.<region>.amazonses.com` (우선순위 10) | **호스트 `send`에만.** 루트 `@` MX(Daum) 아님! |
   | SPF | `TXT` | `send` | `v=spf1 include:amazonses.com ~all` | `send.financedata.kr` |

   *(선택) DMARC* — `TXT` 호스트 `_dmarc` → `v=DMARC1; p=none;` (기존 `_dmarc` 값이 있으면 그대로 두기)

   - ✅ **기존 Daum 메일 수신은 그대로 유지됩니다.** `send`·`resend._domainkey` 서브도메인 레코드만
     추가하므로 루트 `@`의 MX(`ASPMX.daum.net` / `ALT.ASPMX.daum.net`)와 루트 A(`121.133.47.244`)는
     손대지 않습니다. 도레지 화면에 이미 있는 `@` MX·A·NS 레코드는 **수정·삭제하지 마세요.**
   - Resend가 안내하는 호스트가 위와 다른 형태라면(예: `@`에 MX를 넣으라는 화면) **추가하기 전에 멈추고**
     기존 루트 MX를 덮어쓰지 않았는지 확인하세요.
3. **Verify** — *Domains*에서 `financedata.kr` 이 **Verified** 상태인지 확인.
4. **API 키** — *API Keys* → **Create API Key** → 이름 `ai-news` → 권한 **Full access**(Contacts 생성 필요) →
   생성된 `re_…` 값은 바로 **GitHub Secrets**(3단계)에 넣고, 채팅·문서에 남기지 않습니다.
5. **세그먼트** — *Contacts* → **Segments**(2025-11에 Audiences에서 개칭) → **Create Segment** →
   이름 `ai-news-subscribers` → 생성된 **Segment ID**를 복사합니다. (= `RESEND_AUDIENCE_ID`)

## 3단계 — Cloudflare Worker 배포 + GitHub Secrets/Variables

### 3-A. Worker (구독 폼 API 관문)

```bash
cd worker
npx wrangler login
npx wrangler secret put RESEND_API_KEY        # 2단계의 re_… 키
npx wrangler secret put RESEND_AUDIENCE_ID    # 2단계의 Segment ID
npx wrangler deploy
```

- 출력되는 `https://ai-news-subscribe.<your-subdomain>.workers.dev` 주소를 기억합니다.
- 동작 확인: `curl https://ai-news-subscribe.<your-subdomain>.workers.dev/health` → `{"ok":true,...}`

### 3-B. GitHub 리포지토리 설정

리포지토리 → Settings → **Secrets and variables** → **Actions**

| 탭 | 이름 | 값 |
| --- | --- | --- |
| **Secrets** | `RESEND_API_KEY` | Resend API 키 `re_…` |
| **Secrets** | `RESEND_AUDIENCE_ID` | Resend Segment ID |
| **Secrets** | `SENDER_EMAIL` | `이승준 · FinanceData <plusjune@financedata.kr>` |
| **Variables** | `WORKER_ENDPOINT` | `https://ai-news-subscribe.<your-subdomain>.workers.dev/subscribe` |

- `WORKER_ENDPOINT`를 넣은 뒤 Actions → *Deploy site (GitHub Pages)* → **Run workflow** 한 번 실행하면
  사이트 구독 폼이 활성화됩니다.
- 구독 폼이 Worker로 보내는 요청 본문은 `{ "email": "...", "name": "..." }` 뿐이고, 구독자 정보는
  Resend Contacts에만 저장됩니다. `RESEND_API_KEY`는 브라우저로 나가지 않습니다.

---

## 완료 확인

- [ ] `https://ai-news.financedata.kr/` 가 열리고 최신 호 카드가 보인다 (HTTPS 자물쇠)
- [ ] `https://ai-news.financedata.kr/issues/001/` 샘플 호와 하단 구독 폼이 보인다
- [ ] `https://ai-news.financedata.kr/rss.xml` 이 RSS 리더에서 읽힌다
- [ ] 기존 `@financedata.kr` 메일(Daum 스마트워크) 수신이 그대로 된다 — MX를 건드리지 않았는지 확인
- [ ] 테스트 이메일로 구독 폼 제출 → Resend → Contacts에 연락처가 생기고 Segment에 들어간다
- [ ] Actions → *Send issue (manual)* → `mode: preview` 실행 성공 (artifact `email-preview-…` 확인)
- [ ] (선택) `mode: draft` → Resend → Broadcasts에 초안이 생긴다
- [ ] (선택) `mode: send` 는 `status: published` 인 호에서만, 확인 후 실행

## 막히면

- **폼이 "구독 API가 아직 연결되지 않았습니다"** → `vars.WORKER_ENDPOINT` 미설정이거나 마지막 빌드가 이전 값입니다.
  Variables에 값을 넣고 *Deploy site* 워크플로를 다시 실행하세요.
- **폼이 "허용되지 않은 출처"** → `worker/wrangler.toml`의 `ALLOWED_ORIGIN`이 `https://ai-news.financedata.kr`인지 확인 후 재배포.
- **`draft`·`send` 실행 시 "GitHub Secrets 누락"** → 3-B의 Secrets 3개 이름을 정확히 확인.
- **Resend 도메인 미인증** → 2단계 DNS 레코드 재확인 (*Domains* → Verify). DKIM TXT 값은 중간에 잘리거나
  줄바꿈이 들어가지 않도록 Resend 표시값을 한 줄로 그대로 붙여넣습니다.
- **기존 메일이 안 들어옴** → 도레지 DNS에서 루트 `@` MX가 `ASPMX.daum.net` / `ALT.ASPMX.daum.net` 그대로인지,
  NS가 `ns1~3.doregi.com` 그대로인지 확인.
