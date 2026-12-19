/* ═══════════════════════════════════════════════════════════
   تحسينات تفاعلية: ثيم تيليجرام، هابتيك، ولمعة زر القائمة الرئيسي
   ملف مستقل — مش بيلمس منطق التطبيق الأصلي
   ═══════════════════════════════════════════════════════════ */
(function () {
  "use strict";
  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;

  function applyTheme() {
    const root = document.documentElement;
    const p = (tg && tg.themeParams) || {};
    const map = {
      "--z-bg": p.bg_color,
      "--z-bg-2": p.secondary_bg_color,
      "--z-text": p.text_color,
      "--z-hint": p.hint_color,
      "--z-accent": p.button_color,
      "--z-accent-text": p.button_text_color,
    };
    Object.entries(map).forEach(([k, v]) => {
      if (v) root.style.setProperty(k, v);
    });
    if (tg && tg.colorScheme === "light" && !p.bg_color) {
      root.style.setProperty("--z-bg", "#f6f7fb");
      root.style.setProperty("--z-bg-2", "#ffffff");
      root.style.setProperty("--z-text", "#101426");
      root.style.setProperty("--z-hint", "#5b6480");
    }
  }

  function haptic() {
    try {
      if (tg && tg.HapticFeedback) tg.HapticFeedback.impactOccurred("light");
    } catch (_) {}
  }

  // لمسة على أي زر/كارت
  document.addEventListener(
    "pointerdown",
    (event) => {
      const target = event.target.closest(".tab, .chip, .pill, .btn-primary, .card, .send-btn, .icon-btn");
      if (target) haptic();
    },
    { passive: true }
  );

  // لمعة زر تيليجرام الرئيسي (Bot API 7.10+) — لو مدعومة
  function shineMainButton() {
    try {
      const mb = tg && tg.MainButton;
      if (!mb) return;
      if (typeof mb.setParams === "function") mb.setParams({ has_shine_effect: true });
      else mb.hasShineEffect = true;
    } catch (_) {}
  }

  function boot() {
    applyTheme();
    shineMainButton();
    if (tg) {
      try {
        tg.setHeaderColor("secondary_bg_color");
        tg.setBackgroundColor("bg_color");
        tg.expand();
      } catch (_) {}
      if (typeof tg.onEvent === "function") tg.onEvent("themeChanged", applyTheme);
    }
  }


  // ── انتقال ناعم بين الشاشات ──
  function animatePanels() {
    document.querySelectorAll(".tab-panel").forEach((panel) => {
      if (!panel.hidden && !panel.classList.contains("entering")) {
        panel.classList.add("entering");
        panel.addEventListener("animationend", () => panel.classList.remove("entering"), {
          once: true,
        });
      }
    });
  }

  // ── موجة عند الضغط ──
  document.addEventListener(
    "pointerdown",
    (event) => {
      const btn = event.target.closest(".btn-primary, .send-btn");
      if (!btn) return;
      const rect = btn.getBoundingClientRect();
      btn.style.setProperty("--rx", ((event.clientX - rect.left) / rect.width) * 100 + "%");
      btn.style.setProperty("--ry", ((event.clientY - rect.top) / rect.height) * 100 + "%");
      btn.classList.add("ripple");
      setTimeout(() => btn.classList.remove("ripple"), 480);
    },
    { passive: true }
  );

  // ── زر تيليجرام الرئيسي: يظهر «إرسال» لما يكون فيه نص ──
  function wireMainButton() {
    const mb = tg && tg.MainButton;
    const input = document.getElementById("ask-input");
    if (!mb || !input || typeof mb.onClick !== "function") return;
    const sync = () => {
      const has = (input.value || "").trim().length > 0;
      try {
        if (has) {
          mb.setParams({
            text: t("إرسال"),
            has_shine_effect: true,
            color: "#7c5cff",
            text_color: "#ffffff",
          });
          mb.show();
        } else {
          mb.hide();
        }
      } catch (_) {}
    };
    input.addEventListener("input", sync);
    mb.onClick(() => {
      const btn = document.getElementById("ask-send");
      if (btn) btn.click();
      sync();
    });
    sync();
  }

  function start() {
    boot();
    animatePanels();
    wireMainButton();
    document.querySelectorAll(".tab").forEach((tab) =>
      tab.addEventListener("click", () => setTimeout(animatePanels, 10))
    );
    const panels = document.getElementById("app");
    if (panels && typeof MutationObserver === "function") {
      new MutationObserver(() => animatePanels()).observe(panels, {
        subtree: true,
        attributes: true,
        attributeFilter: ["hidden", "class"],
      });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
