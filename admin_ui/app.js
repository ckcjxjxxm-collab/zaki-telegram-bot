/* ═══════════════════════════════════════════════════════════
   ذكي — منطق لوحة الأدمن
   المصادقة: X-Telegram-Init-Data (جوه تيليجرام) أو X-Admin-Token
   ═══════════════════════════════════════════════════════════ */
(function () {
  "use strict";

  const t = (text) => (window.ZI18N ? window.ZI18N.t(text) : text);
  const tf = (text, vars) => (window.ZI18N ? window.ZI18N.tf(text, vars) : text);

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const initData = (tg && tg.initData) || "";
  const TOKEN_KEY = "zaki_admin_token";
  let token = "";
  try {
    token = sessionStorage.getItem(TOKEN_KEY) || "";
  } catch (err) {
    token = "";
  }

  const $ = (id) => document.getElementById(id);
  const state = {
    activeTab: "overview",
    overview: null,
    users: { items: [], total: 0, offset: 0, limit: 30, query: "", loading: false },
    feedback: { items: [], rating: "" },
    providers: [],
    busy: false,
  };

  const KIND_META = {
    app: { label: t("ميني أب"), cls: "pill-cyan", icon: "📱" },
    bot: { label: t("بوت"), cls: "", icon: "🤖" },
    file: { label: t("ملف"), cls: "pill-amber", icon: "📄" },
  };

  // ────────────────────────── أدوات عامة ──────────────────────────

  let toastTimer = null;
  function toast(text, kind) {
    const node = $("toast");
    if (!node) return;
    node.textContent = text;
    node.classList.remove("err", "ok");
    if (kind) node.classList.add(kind);
    node.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => node.classList.remove("show"), 2800);
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function fmtDate(iso) {
    if (!iso) return "—";
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return String(iso).slice(0, 10);
    try {
      return date.toLocaleString("ar-EG", {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch (err) {
      return String(iso).slice(0, 16).replace("T", " ");
    }
  }

  function fmtSize(bytes) {
    const value = Number(bytes) || 0;
    if (value < 1024) return value + " B";
    if (value < 1024 * 1024) return (value / 1024).toFixed(1) + " KB";
    return (value / (1024 * 1024)).toFixed(1) + " MB";
  }

  function userLabel(user) {
    const name = user.first_name || t("بدون اسم");
    const username = user.username ? "@" + user.username : "";
    return username ? name + " (" + username + ")" : name;
  }

  async function askConfirm(message) {
    if (tg && typeof tg.showConfirm === "function" && tg.initData) {
      return await new Promise((resolve) => {
        try {
          tg.showConfirm(message, (ok) => resolve(Boolean(ok)));
        } catch (err) {
          resolve(window.confirm(message));
        }
      });
    }
    return window.confirm(message);
  }

  function authHeaders() {
    if (token) return { "X-Admin-Token": token };
    if (initData) return { "X-Telegram-Init-Data": initData };
    return {};
  }

  async function api(path, options) {
    const opts = options || {};
    const headers = Object.assign({}, authHeaders(), opts.headers || {});
    if (opts.body) headers["Content-Type"] = "application/json";
    const res = await fetch(path, {
      method: opts.method || "GET",
      headers,
      body: opts.body ? JSON.stringify(opts.body) : undefined,
      cache: "no-store",
    });
    let data = null;
    try {
      data = await res.json();
    } catch (err) {
      data = null;
    }
    if (res.status === 401) {
      const error = new Error((data && data.error) || t("غير مصرح."));
      error.status = 401;
      throw error;
    }
    if (!res.ok) {
      const error = new Error((data && data.error) || t("حصلت مشكلة في الطلب."));
      error.status = res.status;
      throw error;
    }
    return data || {};
  }

  // ────────────────────────── المصادقة ──────────────────────────

  function showLogin(errorText) {
    $("state-loading").classList.add("hidden");
    $("state-panel").classList.add("hidden");
    $("state-login").classList.remove("hidden");
    const err = $("login-error");
    if (errorText) {
      err.textContent = errorText;
      err.classList.remove("hidden");
    } else {
      err.classList.add("hidden");
    }
  }

  function showPanel() {
    $("state-loading").classList.add("hidden");
    $("state-login").classList.add("hidden");
    $("state-panel").classList.remove("hidden");
    $("logout-btn").classList.toggle("hidden", !token);
  }

  function handleError(err) {
    if (err && err.status === 401) {
      token = "";
      try {
        sessionStorage.removeItem(TOKEN_KEY);
      } catch (e) {
        /* تجاهل */
      }
      showLogin(t("الجلسة انتهت أو الرمز مش صحيح. سجّل الدخول تاني."));
      return;
    }
    toast((err && err.message) || t("حصلت مشكلة."), "err");
  }

  async function tryEnter() {
    const overview = await api("/admin/api/overview");
    state.overview = overview;
    showPanel();
    renderOverview(overview);
    return overview;
  }

  async function bootAuth() {
    // جرّب الرمز المحفوظ الأول (لو موجود)، وبعدين initData بتاع تيليجرام
    try {
      await tryEnter();
      return;
    } catch (err) {
      if (err.status !== 401) {
        $("state-loading").classList.add("hidden");
        $("state-login").classList.remove("hidden");
        $("login-error").textContent = tf("مش قادر أوصل للسيرفر: {msg}", { msg: err.message || "" });
        $("login-error").classList.remove("hidden");
        return;
      }
    }
    if (token) {
      token = "";
      try {
        sessionStorage.removeItem(TOKEN_KEY);
      } catch (e) {
        /* تجاهل */
      }
      if (initData) {
        try {
          await tryEnter();
          return;
        } catch (err) {
          if (err.status !== 401) {
            toast(err.message || t("حصلت مشكلة."), "err");
          }
        }
      }
    }
    showLogin();
  }

  async function onLoginSubmit(event) {
    event.preventDefault();
    const input = $("login-token");
    const value = (input.value || "").trim();
    if (!value) return;
    token = value;
    try {
      sessionStorage.setItem(TOKEN_KEY, token);
    } catch (err) {
      /* تجاهل */
    }
    const btn = $("login-form").querySelector("button");
    btn.disabled = true;
    try {
      await tryEnter();
      input.value = "";
      toast(t("أهلًا بيك في لوحة التحكم 👋"), "ok");
    } catch (err) {
      token = "";
      try {
        sessionStorage.removeItem(TOKEN_KEY);
      } catch (e) {
        /* تجاهل */
      }
      showLogin(
        err.status === 401
          ? t("الرمز غلط. اتأكد من ADMIN_PANEL_TOKEN في .env.")
          : err.message || t("مش قادر أدخل دلوقتي.")
      );
      input.focus();
    } finally {
      btn.disabled = false;
    }
  }

  async function logout() {
    token = "";
    try {
      sessionStorage.removeItem(TOKEN_KEY);
    } catch (err) {
      /* تجاهل */
    }
    if (initData) {
      // ممكن يكون فتحها من تيليجرام كأدمن — نجرّب initData
      try {
        await tryEnter();
        return;
      } catch (err) {
        /* نكمل للوجين */
      }
    }
    showLogin();
  }

  // ────────────────────────── نظرة عامة ──────────────────────────

  function statCard(label, value, tone) {
    const card = el("div", "stat-card " + (tone || "tone-violet"));
    card.appendChild(el("b", "", value));
    card.appendChild(el("span", "", label));
    return card;
  }

  function providerPill(item) {
    const pill = el("span", "pill");
    if (item.state === "ready") {
      pill.classList.add("pill-green");
      pill.textContent = t("🟢 شغال");
    } else {
      pill.classList.add("pill-amber");
      pill.textContent = tf("🟡 متوقف {s}ث", { s: item.cooldown_seconds });
    }
    return pill;
  }

  function renderOverview(data) {
    const stats = $("overview-stats");
    stats.textContent = "";
    const cards = [
      [t("👥 المستخدمين"), data.users, "tone-violet"],
      [t("🟢 نشطين النهارده"), data.active_today, "tone-green"],
      [t("✨ جداد النهارده"), data.new_today, "tone-cyan"],
      [t("🔋 رصيد متبقي"), data.credits_left, "tone-amber"],
      [t("💸 رصيد مستهلك"), data.credits_spent, "tone-pink"],
      [t("💬 رسائل"), data.messages, "tone-blue"],
      [t("🛠️ مشاريع"), data.projects, "tone-violet"],
      [t("🧠 حقائق محفوظة"), data.facts, "tone-cyan"],
      [t("🎁 إحالات ناجحة"), data.referrals, "tone-amber"],
      [t("👍 تقييم إيجابي"), data.rated_up, "tone-green"],
      [t("👎 تقييم سلبي"), data.rated_down, "tone-pink"],
      [t("📚 أمثلة تدريب"), data.dataset_examples, "tone-blue"],
      [t("🚫 حسابات موقوفة"), data.banned_users, "tone-pink"],
      [t("👋 ترحيب / دعوة"), (data.welcome_credits || 0) + " / +" + (data.referral_credits || 0), "tone-violet"],
    ];
    cards.forEach((row) => stats.appendChild(statCard(row[0], row[1], row[2])));

    // المزوّدين
    const providers = data.providers || [];
    const pill = $("providers-pill");
    pill.textContent = tf("{n} مزوّد · {vision}", {
      n: providers.length,
      vision: t(data.has_vision ? t("👁️ بصري متاح") : t("بدون بصري")),
    });
    const list = $("overview-providers");
    list.textContent = "";
    if (!providers.length) {
      list.appendChild(el("p", "empty-note", t("مفيش مزوّدين متسجلين.")));
    } else {
      providers.forEach((item) => {
        const row = el("div", "mini-row");
        const name = el("span");
        const dot = item.state === "ready" ? "🟢" : "🟡";
        name.textContent = dot + " " + item.name + " · " + item.model + (item.supports_vision ? " 👁️" : "");
        row.appendChild(name);
        row.appendChild(providerPill(item));
        list.appendChild(row);
      });
    }

    // التكلفة
    const costs = data.costs || {};
    const names = data.action_names || {};
    $("pricing-pill").textContent = tf("ترحيب {w} · دعوة +{r}", {
      w: data.welcome_credits,
      r: data.referral_credits,
    });
    const costList = $("overview-costs");
    costList.textContent = "";
    ["chat", "vision", "file", "app", "bot"].forEach((key) => {
      if (costs[key] == null) return;
      const li = el("li");
      li.appendChild(el("span", "", t(names[key] || key)));
      li.appendChild(el("span", "val", tf("{n} رسالة", { n: costs[key] })));
      costList.appendChild(li);
    });

    // الداعمين
    const top = data.top_referrers || [];
    const topList = $("top-referrers");
    topList.textContent = "";
    if (!top.length) {
      topList.appendChild(el("p", "empty-note", t("لسه مفيش إحالات ناجحة.")));
    } else {
      top.forEach((row, index) => {
        const item = el("div", "mini-row");
        const label = el("span");
        label.textContent =
          (index === 0 ? "🥇 " : index === 1 ? "🥈 " : index === 2 ? "🥉 " : "#" + (index + 1) + " ") +
          userLabel(row) +
          " · " +
          row.user_id;
        item.appendChild(label);
        item.appendChild(el("span", "pill pill-green", "🎁 " + row.referral_count + " · 🔋 " + row.credits));
        topList.appendChild(item);
      });
    }
  }

  async function loadOverview() {
    try {
      const data = await api("/admin/api/overview");
      state.overview = data;
      renderOverview(data);
    } catch (err) {
      handleError(err);
    }
  }

  // ────────────────────────── المستخدمين ──────────────────────────

  function renderUsers() {
    const list = $("users-list");
    list.textContent = "";
    const users = state.users.items;
    if (!users.length) {
      list.appendChild(el("p", "empty-note", t("مفيش نتائج.")));
    }
    users.forEach((user) => list.appendChild(buildUserCard(user)));

    $("users-summary").textContent =
      tf("بيتم عرض {n} من إجمالي {total} مستخدم", { n: users.length, total: state.users.total }) +
      (state.users.query ? tf(" (بحث: {q})", { q: state.users.query }) : "");
    $("users-more").classList.toggle("hidden", users.length >= state.users.total);
  }

  function buildUserCard(user) {
    const card = el("div", "item" + (user.banned ? " banned" : ""));

    const head = el("div", "item-head");
    const identity = el("div");
    identity.appendChild(el("div", "item-title", user.first_name || t("بدون اسم")));
    identity.appendChild(
      el("div", "item-sub", (user.username ? "@" + user.username + " · " : "") + "ID " + user.user_id)
    );
    head.appendChild(identity);

    const badges = el("div", "item-badges");
    if (user.banned) badges.appendChild(el("span", "pill pill-red", t("🚫 موقوف")));
    if (user.referral_awarded === 1) badges.appendChild(el("span", "pill pill-green", t("🎁 إحالة محسوبة")));
    else if (user.referred_by) badges.appendChild(el("span", "pill pill-amber", t("⏳ إحالة معلّقة")));
    head.appendChild(badges);
    card.appendChild(head);

    const metrics = el("div", "metrics");
    const addMetric = (text, cls) => metrics.appendChild(el("span", "metric " + (cls || ""), text));
    addMetric("🔋 " + user.credits, "metric-violet");
    addMetric(tf("📉 مستهلك {n}", { n: user.used_total }));
    addMetric(tf("🎁 إحالات {n}", { n: user.referral_count }));
    if (user.referred_by) addMetric(tf("👤 دعاه {n}", { n: user.referred_by }));
    addMetric("🗓️ " + fmtDate(user.last_seen));
    card.appendChild(metrics);

    const actions = el("div", "item-actions");

    const deltaInput = el("input");
    deltaInput.type = "number";
    deltaInput.placeholder = t("± رسالة");
    deltaInput.setAttribute("aria-label", t("تغيير الرصيد"));
    const applyDelta = async () => {
      const delta = parseInt(deltaInput.value, 10);
      if (!delta || Number.isNaN(delta)) {
        toast(t("اكتب رقم صحيح للتغيير."), "err");
        return;
      }
      await changeCredits(user, { delta });
      deltaInput.value = "";
    };
    deltaInput.addEventListener("keydown", (event) => {
      if (event.key === "Enter") applyDelta();
    });
    const deltaBtn = el("button", "btn btn-sm btn-success", t("➕ تطبيق"));
    deltaBtn.type = "button";
    deltaBtn.addEventListener("click", applyDelta);

    const setInput = el("input");
    setInput.type = "number";
    setInput.min = "0";
    setInput.placeholder = t("تعيين إلى");
    setInput.setAttribute("aria-label", t("تعيين الرصيد"));
    const applySet = async () => {
      const value = parseInt(setInput.value, 10);
      if (value < 0 || Number.isNaN(value)) {
        toast(t("اكتب رصيد صحيح من 0 وأعلى."), "err");
        return;
      }
      await changeCredits(user, { set: value });
      setInput.value = "";
    };
    setInput.addEventListener("keydown", (event) => {
      if (event.key === "Enter") applySet();
    });
    const setBtn = el("button", "btn btn-sm", t("🎯 تعيين"));
    setBtn.type = "button";
    setBtn.addEventListener("click", applySet);

    const banBtn = el(
      "button",
      "btn btn-sm " + (user.banned ? "btn-success" : "btn-danger"),
      user.banned ? t("✅ فك الحظر") : t("🚫 حظر")
    );
    banBtn.type = "button";
    banBtn.addEventListener("click", () => toggleBan(user, banBtn));

    actions.appendChild(deltaInput);
    actions.appendChild(deltaBtn);
    actions.appendChild(el("span", "action-divider"));
    actions.appendChild(setInput);
    actions.appendChild(setBtn);
    actions.appendChild(el("span", "action-divider"));
    actions.appendChild(banBtn);
    card.appendChild(actions);

    return card;
  }

  async function changeCredits(user, payload) {
    try {
      const res = await api("/admin/api/users/" + encodeURIComponent(user.user_id) + "/credits", {
        method: "POST",
        body: payload,
      });
      user.credits = res.credits;
      renderUsers();
      toast(tf("تم تحديث رصيد {u} → {c} رسالة ✅", { u: userLabel(user), c: res.credits }), "ok");
    } catch (err) {
      handleError(err);
    }
  }

  async function toggleBan(user, btn) {
    const next = !user.banned;
    const ok = await askConfirm(
      next
        ? tf("تحظر {u} ({id})؟ مش هيقدر يستخدم البوت.", { u: userLabel(user), id: user.user_id })
        : tf("تفك الحظر عن {u}؟", { u: userLabel(user) })
    );
    if (!ok) return;
    btn.disabled = true;
    try {
      await api("/admin/api/users/" + encodeURIComponent(user.user_id) + "/ban", {
        method: "POST",
        body: { banned: next },
      });
      user.banned = next ? 1 : 0;
      renderUsers();
      toast(next ? t("اتحظر الحساب 🚫") : t("اتفك الحظر ✅"), "ok");
    } catch (err) {
      handleError(err);
    } finally {
      btn.disabled = false;
    }
  }

  async function loadUsers(reset) {
    if (state.users.loading) return;
    state.users.loading = true;
    if (reset) {
      state.users.offset = 0;
      state.users.items = [];
      state.users.query = ($("user-search").value || "").trim();
      state.users.offset = 0;
    }
    const more = $("users-more");
    more.disabled = true;
    try {
      const params = new URLSearchParams({
        limit: String(state.users.limit),
        offset: String(state.users.offset),
      });
      if (state.users.query) params.set("q", state.users.query);
      const data = await api("/admin/api/users?" + params.toString());
      state.users.items = state.users.items.concat(data.users || []);
      state.users.total = data.total || 0;
      state.users.offset = state.users.items.length;
      renderUsers();
    } catch (err) {
      handleError(err);
    } finally {
      state.users.loading = false;
      more.disabled = false;
    }
  }

  // ────────────────────────── المزوّدين ──────────────────────────

  function renderProviders() {
    const list = $("providers-list");
    list.textContent = "";
    const items = state.providers || [];
    const overview = state.overview || {};
    $("providers-vision-pill").textContent = overview.has_vision ? t("👁️ قراءة الصور متاحة") : t("👁️ قراءة الصور مش مفعّلة");
    if (!items.length) {
      list.appendChild(el("p", "empty-note", t("مفيش مزوّدين متسجلين.")));
      return;
    }
    items.forEach((item) => {
      const card = el("div", "item provider-item");
      const head = el("div", "item-head");
      const info = el("div");
      info.appendChild(el("div", "item-title", item.name + (item.supports_vision ? t(" · 👁️ بصري") : "")));
      info.appendChild(el("div", "url", item.model + " — " + item.base_url));
      head.appendChild(info);

      const badges = el("div", "item-badges");
      badges.appendChild(providerPill(item));
      head.appendChild(badges);
      card.appendChild(head);

      const metrics = el("div", "metrics");
      metrics.appendChild(el("span", "metric metric-ok", tf("✅ نجاح {n}", { n: item.successes })));
      metrics.appendChild(
          el("span", "metric " + (item.failures ? "metric-bad" : ""), tf("❌ فشل {n}", { n: item.failures }))
        );
      metrics.appendChild(el("span", "metric", "⏱️ " + item.last_latency_ms + "ms"));
      if (item.cooldown_seconds) {
        metrics.appendChild(el("span", "metric metric-bad", tf("🕒 متوقف {s}ث", { s: item.cooldown_seconds })));
      }
      card.appendChild(metrics);

      if (item.last_error) {
        card.appendChild(el("div", "provider-error", tf("⚠️ آخر خطأ: {e}", { e: item.last_error })));
      }

      const actions = el("div", "item-actions");
      const resetBtn = el("button", "btn btn-sm btn-success", t("♻️ إعادة تفعيل"));
      resetBtn.type = "button";
      resetBtn.addEventListener("click", () => providerAction(item.name, "reset", resetBtn));
      const failBtn = el("button", "btn btn-sm btn-danger", t("⏸️ تعطيل مؤقت (15 د)"));
      failBtn.type = "button";
      failBtn.addEventListener("click", () => providerAction(item.name, "fail", failBtn));
      actions.appendChild(resetBtn);
      actions.appendChild(failBtn);
      card.appendChild(actions);

      list.appendChild(card);
    });
  }

  async function loadProviders() {
    try {
      const data = await api("/admin/api/providers");
      state.providers = data.items || [];
      if (state.overview) {
        state.overview.providers = state.providers;
        state.overview.has_vision = data.has_vision;
        state.overview.provider_count = data.provider_count;
      }
      renderProviders();
    } catch (err) {
      handleError(err);
    }
  }

  async function providerAction(name, action, btn) {
    const ok = await askConfirm(
      action === "fail"
        ? tf("تعطّل المزوّد «{name}» مؤقتًا لمدة 15 دقيقة؟", { name: name })
        : tf("تعيد تفعيل المزوّد «{name}» وتصفّر عدّاد فشله؟", { name: name })
    );
    if (!ok) return;
    btn.disabled = true;
    try {
      const data = await api(
        "/admin/api/providers/" + encodeURIComponent(name) + "/" + action,
        { method: "POST", body: {} }
      );
      state.providers = data.items || [];
      if (state.overview) state.overview.providers = state.providers;
      renderProviders();
      toast(action === "fail" ? t("اتعطّل المزوّد مؤقتًا ⏸️") : t("اتفعّل المزوّد تاني ♻️"), "ok");
    } catch (err) {
      handleError(err);
    } finally {
      btn.disabled = false;
    }
  }

  // ────────────────────────── التقييمات ──────────────────────────

  function renderFeedback() {
    const list = $("feedback-list");
    list.textContent = "";
    const items = state.feedback.items || [];
    $("feedback-pill").textContent = tf("{n} تقييم", { n: items.length });
    if (!items.length) {
      list.appendChild(el("p", "empty-note", t("مفيش تقييمات في الفلتر ده لسه.")));
      return;
    }
    items.forEach((row) => {
      const card = el("div", "item feedback-item");
      const head = el("div", "item-head");
      const who = el("div");
      who.appendChild(el("div", "item-title", userLabel(row)));
      who.appendChild(el("div", "item-sub", "ID " + row.user_id + " · #" + row.id));
      head.appendChild(who);
      const badge = el(
        "span",
        "pill " + (row.rating > 0 ? "pill-green" : "pill-red"),
        row.rating > 0 ? t("👍 إيجابي") : t("👎 سلبي")
      );
      head.appendChild(badge);
      card.appendChild(head);

      const q = el("div");
      q.appendChild(el("span", "label", t("سؤال المستخدم")));
      q.appendChild(el("p", "q", row.prompt || "—"));
      card.appendChild(q);

      const fold = el("details", "answer-fold");
      if ((row.answer || "").length < 260) fold.open = true;
      fold.appendChild(el("summary", "", t("رد البوت")));
      fold.appendChild(el("div", "a", row.answer || "—"));
      card.appendChild(fold);

      card.appendChild(el("div", "item-sub", fmtDate(row.created_at)));
      list.appendChild(card);
    });
  }

  async function loadFeedback() {
    try {
      let url = "/admin/api/feedback?limit=40";
      if (state.feedback.rating) url += "&rating=" + encodeURIComponent(state.feedback.rating);
      const data = await api(url);
      state.feedback.items = data.items || [];
      renderFeedback();
    } catch (err) {
      handleError(err);
    }
  }

  // ────────────────────────── المشاريع ──────────────────────────

  async function loadProjects() {
    try {
      const data = await api("/admin/api/projects?limit=40");
      const items = data.items || [];
      const list = $("projects-list");
      list.textContent = "";
      $("projects-pill").textContent = tf("{n} مشروع", { n: items.length });
      if (!items.length) {
        list.appendChild(el("p", "empty-note", t("لسه مفيش مشاريع.")));
        return;
      }
      items.forEach((row) => {
        const meta = KIND_META[row.kind] || { label: row.kind, cls: "pill-amber", icon: "📄" };
        const card = el("div", "item");
        const head = el("div", "item-head");
        const info = el("div");
        info.appendChild(el("div", "item-title", row.title || t("بدون عنوان")));
        info.appendChild(
          el("div", "item-sub", "ID " + row.id + " · " + userLabel(row) + " · ID " + row.user_id)
        );
        head.appendChild(info);
        const badges = el("div", "item-badges");
        badges.appendChild(el("span", "pill " + meta.cls, meta.icon + " " + meta.label));
        head.appendChild(badges);
        card.appendChild(head);

        const metrics = el("div", "metrics");
        metrics.appendChild(el("span", "metric", "📄 " + (row.kind === "file" ? row.title : "index.html / bot.py")));
        metrics.appendChild(el("span", "metric", "📦 " + fmtSize(row.size_bytes)));
        metrics.appendChild(el("span", "metric", "🗓️ " + fmtDate(row.created_at)));
        card.appendChild(metrics);

        if (row.kind === "app" && row.token) {
          const actions = el("div", "item-actions");
          const link = el("a", "btn btn-sm btn-primary", t("👁️ معاينة"));
          link.href = location.origin + "/preview/" + encodeURIComponent(row.token) + "/";
          link.target = "_blank";
          link.rel = "noopener";
          actions.appendChild(link);
          card.appendChild(actions);
        }
        list.appendChild(card);
      });
    } catch (err) {
      handleError(err);
    }
  }

  // ────────────────────────── الإذاعة ──────────────────────────

  async function sendBroadcast() {
    const input = $("broadcast-text");
    const text = (input.value || "").trim();
    if (!text) {
      toast(t("اكتب نص الرسالة الأول."), "err");
      input.focus();
      return;
    }
    const total = state.overview ? state.overview.users : "?";
    const ok = await askConfirm(
      tf("هتبعت الرسالة دي لكل المستخدمين ({n} مستخدم). متأكد إن النص نهائي وهتبعتها؟", { n: total })
    );
    if (!ok) return;
    const btn = $("broadcast-send");
    btn.disabled = true;
    const result = $("broadcast-result");
    result.classList.add("hidden");
    try {
      const res = await api("/admin/api/broadcast", { method: "POST", body: { text } });
      result.textContent =
        tf("✅ اترسلت لـ {sent} من {total} مستخدم", { sent: res.sent, total: res.total }) +
        (res.failed ? tf(" — فشل {f} (ممكن يكونوا حاظرين البوت).", { f: res.failed }) : ".");
      result.classList.remove("hidden");
      toast(t("خلصت الإذاعة 📢"), "ok");
    } catch (err) {
      handleError(err);
    } finally {
      btn.disabled = false;
    }
  }

  // ────────────────────────── الداتاسِت ──────────────────────────

  async function downloadDataset() {
    const btn = $("dataset-download");
    btn.disabled = true;
    try {
      const res = await fetch("/admin/api/dataset.jsonl", { headers: authHeaders(), cache: "no-store" });
      if (res.status === 401) {
        const err = new Error(t("غير مصرح."));
        err.status = 401;
        throw err;
      }
      if (!res.ok) throw new Error(t("مش قادر أجهّز الملف."));
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "finetune_dataset.jsonl";
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      setTimeout(() => URL.revokeObjectURL(url), 4000);
      toast(t("تم تنزيل الملف 📚"), "ok");
    } catch (err) {
      handleError(err);
    } finally {
      btn.disabled = false;
    }
  }

  // ────────────────────────── التابات والتحديث ──────────────────────────

  async function switchTab(name) {
    state.activeTab = name;
    document.querySelectorAll(".tab").forEach((tab) => {
      const active = tab.dataset.tab === name;
      tab.classList.toggle("active", active);
      tab.setAttribute("aria-selected", active ? "true" : "false");
    });
    document.querySelectorAll(".tab-panel").forEach((panel) => {
      panel.classList.toggle("hidden", panel.id !== "tab-" + name);
    });
    await loadTab(name);
  }

  document.addEventListener("langchange", function () {
    // إعادة رسم المحتوى الديناميكي باللغة الجديدة (النصوص المولّدة في JS)
    try {
      if (state.overview) renderOverview(state.overview);
      if (state.users) renderUsers();
      if (state.providers && state.providers.length !== undefined) renderProviders();
      if (state.activeTab) loadTab(state.activeTab);
      if (window.ZI18N) window.ZI18N.apply(document.body);
      const toastEl = document.getElementById("toast");
      if (toastEl) {
        toastEl.textContent = "";
        toastEl.classList.add("hidden");
      }
    } catch (err) {
      /* الترجمة مش بتكسر اللوحة */
    }
  });

  async function loadTab(name) {
    if (name === "overview") await loadOverview();
    else if (name === "users") await loadUsers(true);
    else if (name === "providers") await loadProviders();
    else if (name === "feedback") await loadFeedback();
    else if (name === "projects") await loadProjects();
    else if (name === "dataset") await loadOverview();
  }

  async function refreshAll() {
    if (state.busy) return;
    state.busy = true;
    const btn = $("refresh-btn");
    if (btn) btn.classList.add("spinning");
    try {
      await loadOverview();
      if (state.activeTab !== "overview") await loadTab(state.activeTab);
      toast(t("تم التحديث ✨"), "ok");
    } finally {
      state.busy = false;
      if (btn) btn.classList.remove("spinning");
    }
  }

  // ────────────────────────── الأحداث ──────────────────────────

  function bindEvents() {
    $("login-form").addEventListener("submit", onLoginSubmit);
    $("logout-btn").addEventListener("click", logout);
    $("refresh-btn").addEventListener("click", refreshAll);

    document.querySelectorAll(".tab").forEach((tab) => {
      tab.addEventListener("click", () => switchTab(tab.dataset.tab));
    });
    document.querySelectorAll("[data-goto]").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.goto));
    });

    $("user-search-btn").addEventListener("click", () => loadUsers(true));
    $("user-search").addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        loadUsers(true);
      }
    });
    $("users-more").addEventListener("click", () => loadUsers(false));

    document.querySelectorAll("#feedback-filters .seg").forEach((seg) => {
      seg.addEventListener("click", () => {
        document.querySelectorAll("#feedback-filters .seg").forEach((other) => other.classList.remove("active"));
        seg.classList.add("active");
        state.feedback.rating = seg.dataset.rating || "";
        loadFeedback();
      });
    });

    const bc = $("broadcast-text");
    bc.addEventListener("input", () => {
      $("broadcast-count").textContent = String(bc.value.length);
    });
    $("broadcast-send").addEventListener("click", sendBroadcast);
    $("dataset-download").addEventListener("click", downloadDataset);
  }

  async function boot() {
    if (tg) {
      try {
        tg.ready();
        tg.expand();
        if (typeof tg.setHeaderColor === "function") tg.setHeaderColor("#060913");
        if (typeof tg.setBackgroundColor === "function") tg.setBackgroundColor("#060913");
      } catch (err) {
        /* تجاهل */
      }
    }
    bindEvents();
    await bootAuth();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
