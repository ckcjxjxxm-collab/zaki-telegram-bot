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

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
