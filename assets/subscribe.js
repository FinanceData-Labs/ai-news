/* FinanceData AI News — 구독 폼 스크립트 (v0.1)
 * <form class="subscribe-form" data-endpoint="https://...workers.dev/subscribe">
 *   → POST JSON { email, name, hp }  →  Cloudflare Worker  →  Resend Contacts
 * 구독자 이메일은 브라우저에서 Worker로만 전송되며 어디에도 저장·기록되지 않습니다.
 */
(function () {
  "use strict";

  var EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  var PLACEHOLDER_RE = /YOUR_SUBDOMAIN/i;

  function setMessage(form, text, kind) {
    var msg = form.querySelector(".form-msg");
    if (!msg) return;
    msg.textContent = text || "";
    msg.className = "form-msg" + (kind ? " is-" + kind : "");
  }

  function setUp(form) {
    var endpoint = (form.getAttribute("data-endpoint") || "").trim();
    var btn = form.querySelector('button[type="submit"]');
    var emailInput = form.elements.email;
    var nameInput = form.elements.name;
    var hpInput = form.elements.hp;

    form.addEventListener("submit", function (ev) {
      ev.preventDefault();

      var email = (emailInput && emailInput.value ? emailInput.value : "").trim();
      var name = (nameInput && nameInput.value ? nameInput.value : "").trim();
      var hp = (hpInput && hpInput.value ? hpInput.value : "").trim();

      if (!EMAIL_RE.test(email) || email.length > 320) {
        setMessage(form, "이메일 주소를 정확히 입력해 주세요.", "error");
        if (emailInput) emailInput.focus();
        return;
      }

      if (!endpoint || PLACEHOLDER_RE.test(endpoint)) {
        setMessage(
          form,
          "구독 API가 아직 연결되지 않았습니다. (로컬 미리보기 또는 초기 설정 전)",
          "error"
        );
        return;
      }

      if (btn) {
        btn.disabled = true;
        btn.textContent = "구독 처리 중…";
      }
      setMessage(form, "", "");

      fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email, name: name, hp: hp }),
      })
        .then(function (res) {
          return res
            .json()
            .catch(function () {
              return {};
            })
            .then(function (data) {
              return { ok: res.ok, data: data || {} };
            });
        })
        .then(function (result) {
          if (result.ok && result.data.ok) {
            setMessage(
              form,
              result.data.alreadySubscribed
                ? "이미 구독 중입니다. 다음 호부터 계속 받아보실 수 있습니다."
                : "구독이 완료되었습니다. 다음 호부터 받아보실 수 있습니다.",
              "success"
            );
            form.reset();
            if (btn) btn.textContent = "구독 완료";
          } else {
            setMessage(
              form,
              result.data.error || "구독에 실패했습니다. 잠시 후 다시 시도해 주세요.",
              "error"
            );
            if (btn) {
              btn.disabled = false;
              btn.textContent = "구독하기";
            }
          }
        })
        .catch(function () {
          setMessage(form, "네트워크 오류로 구독하지 못했습니다. 잠시 후 다시 시도해 주세요.", "error");
          if (btn) {
            btn.disabled = false;
            btn.textContent = "구독하기";
          }
        });
    });
  }

  function init() {
    var forms = document.querySelectorAll("form.subscribe-form");
    for (var i = 0; i < forms.length; i++) setUp(forms[i]);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
