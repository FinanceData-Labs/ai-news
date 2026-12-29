/**
 * FinanceData AI News — 구독 API (Cloudflare Worker, v0.1)
 *
 *   POST /subscribe  { email, name?, hp? }
 *      → 이메일 형식 검증 → Resend Contacts 생성 (+ RESEND_AUDIENCE_ID 세그먼트 추가)
 *      → JSON 응답 { ok: true } | { ok: false, error: "..." }
 *   GET  /health     → { ok: true, service: "ai-news-subscribe" }
 *
 * 환경 변수
 *   Secret : RESEND_API_KEY, RESEND_AUDIENCE_ID  (Resend Segment ID. 2025-11에 Audience→Segment 개칭, 같은 ID)
 *   Var    : ALLOWED_ORIGIN (기본 https://ai-news.financedata.kr)
 *
 * 개인정보 원칙: 구독자 이메일·이름은 Resend Contacts에만 저장한다. 로그·응답·GitHub 어디에도 남기지 않는다.
 */

const RESEND_API = "https://api.resend.com";
const DEFAULT_ORIGIN = "https://ai-news.financedata.kr";

// 로컬 미리보기(localhost:8000)에서 구독 폼을 시험할 수 있도록 허용하는 개발용 출처
const DEV_ORIGINS = new Set(["http://localhost:8000", "http://127.0.0.1:8000"]);

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

function corsHeaders(request, env) {
  const origin = request.headers.get("Origin") || "";
  const allowed = env.ALLOWED_ORIGIN || DEFAULT_ORIGIN;
  const isAllowed = origin === allowed || DEV_ORIGINS.has(origin);

  const headers = {
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
    "Access-Control-Max-Age": "86400",
    Vary: "Origin",
  };
  if (isAllowed) headers["Access-Control-Allow-Origin"] = origin;
  return headers;
}

function json(data, status, headers) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      ...headers,
    },
  });
}

function sanitizeName(value) {
  if (typeof value !== "string") return "";
  return value
    .trim()
    .slice(0, 80)
    .replace(/[\u0000-\u001f\u007f<>]/g, "")
    .trim();
}

export default {
  async fetch(request, env) {
    const headers = corsHeaders(request, env);
    const url = new URL(request.url);

    // CORS preflight
    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers });
    }

    if (url.pathname === "/health" && request.method === "GET") {
      return json({ ok: true, service: "ai-news-subscribe" }, 200, headers);
    }

    if (url.pathname !== "/subscribe") {
      return json({ ok: false, error: "찾을 수 없는 경로입니다." }, 404, headers);
    }
    if (request.method !== "POST") {
      return json({ ok: false, error: "POST만 허용됩니다." }, 405, headers);
    }

    // 출처 검사: 브라우저에서 온 요청은 허용 출처만 통과시킨다 (CORS 헤더만으로는 부족).
    const origin = request.headers.get("Origin");
    const allowed = env.ALLOWED_ORIGIN || DEFAULT_ORIGIN;
    if (origin && origin !== allowed && !DEV_ORIGINS.has(origin)) {
      return json({ ok: false, error: "허용되지 않은 출처입니다." }, 403, headers);
    }

    let body;
    try {
      body = await request.json();
    } catch {
      return json({ ok: false, error: "요청 형식이 올바르지 않습니다." }, 400, headers);
    }
    if (!body || typeof body !== "object") {
      return json({ ok: false, error: "요청 형식이 올바르지 않습니다." }, 400, headers);
    }

    // 허니팟: 숨김 필드(hp)가 채워져 있으면 봇으로 보고 저장하지 않고 성공 응답만 돌려준다.
    if (typeof body.hp === "string" && body.hp.trim() !== "") {
      return json({ ok: true }, 200, headers);
    }

    const email = typeof body.email === "string" ? body.email.trim().toLowerCase() : "";
    if (!email || email.length > 320 || !EMAIL_RE.test(email)) {
      return json({ ok: false, error: "이메일 주소를 확인해 주세요." }, 400, headers);
    }
    const name = sanitizeName(body.name);

    if (!env.RESEND_API_KEY || !env.RESEND_AUDIENCE_ID) {
      console.error("ai-news-subscribe: RESEND_API_KEY 또는 RESEND_AUDIENCE_ID secret이 없습니다.");
      return json({ ok: false, error: "구독 서비스가 아직 설정되지 않았습니다." }, 503, headers);
    }

    const payload = {
      email,
      unsubscribed: false,
      // Resend 2025-11 이후 전역 Contacts 모델: 세그먼트 ID로 구독 목록에 추가
      segments: [{ id: env.RESEND_AUDIENCE_ID }],
    };
    if (name) payload.first_name = name;

    let upstream;
    try {
      upstream = await fetch(`${RESEND_API}/contacts`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${env.RESEND_API_KEY}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      });
    } catch (err) {
      console.error("ai-news-subscribe: Resend 요청 실패", err && err.message);
      return json(
        { ok: false, error: "구독 처리 중 오류가 발생했습니다. 잠시 후 다시 시도해 주세요." },
        502,
        headers
      );
    }

    let data = {};
    try {
      data = await upstream.json();
    } catch {
      data = {};
    }

    if (upstream.ok) {
      return json({ ok: true }, 200, headers);
    }

    const message = String((data && (data.message || data.error)) || "");
    // 이미 등록된 연락처면 성공으로 처리 (재구독·중복 클릭)
    if (upstream.status === 409 || /already exists/i.test(message)) {
      return json({ ok: true, alreadySubscribed: true }, 200, headers);
    }

    console.error("ai-news-subscribe: Resend 오류", upstream.status, message);
    return json(
      { ok: false, error: "구독 처리에 실패했습니다. 잠시 후 다시 시도해 주세요." },
      502,
      headers
    );
  },
};
