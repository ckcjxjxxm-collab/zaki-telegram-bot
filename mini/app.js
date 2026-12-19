/* ═══════════════════════════════════════════════════════════
   ذكي — منطق التطبيق المصغّر (Mini App)
   المصادقة: X-Telegram-Init-Data (يتحقق منه السيرفر)
   الإرسال للبوت: Telegram.WebApp.sendData(JSON)
   ═══════════════════════════════════════════════════════════ */
(function () {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
  const t = (text) => (window.ZI18N ? window.ZI18N.t(text) : text);
  const tf = (text, vars) => (window.ZI18N ? window.ZI18N.tf(text, vars) : text);

  const $ = (id) => document.getElementById(id);
  const state = {
    me: null,
    facts: [],
    projects: [],
    reminders: [],
    loaded: { facts: false, projects: false, reminders: false },
    activeTab: "home",
    sheetType: "app",
    busy: false,
  };

  const MAKER_META = {
    app: {
      title: t("📱 اطلب ميني أب جديد"),
      hint: t("اوصف التطبيق اللي عايزه بالتفصيل: الوظائف، الشكل، وأي حسابات أو أدوات. ذكي هيبني ملف HTML كامل بمعاينة ولينك."),
      placeholder: t("مثال: تطبيق آلة حاسبة للراتب المصري بيحسب الضرايب والتأمينات ويعرض النتيجة برسم بسيط…"),
      suggestions: [
        t("آلة حاسبة للراتب المصري بالضرايب والتأمينات"),
        t("سبحة إلكترونية بتصميم أنيق وعدّاد وأذكار"),
        t("قائمة مهام يومية مع حفظ تلقائي"),
        t("حاسبة تقسيمة فاتورة الأكل بين الأصحاب"),
      ],
    },
    bot: {
      title: t("🤖 اطلب بوت تيليجرام جديد"),
      hint: t("اوصف البوت: بيعمل إيه؟ بيرد إزاي؟ محتاج أوامر إيه؟ هيرجعلك كود Python كامل (aiogram 3)."),
      placeholder: t("مثال: بوت لإدارة حجز مواعيد عيادة، بيعرض الأوقات المتاحة ويأكد الحجز…"),
      suggestions: [
        t("بوت رد تلقائي على العملاء بردود جاهزة"),
        t("بوت ألعاب أسئلة وثقافة مع نقاط"),
        t("بوت حفظ ملاحظات ومهام بأوامر"),
        t("بوت يرسل رسالة ترحيب لأي عضو جديد"),
      ],
    },
    file: {
      title: t("📄 اطلب ملف جاهز"),
      hint: t("اوصف الملف المطلوب: النوع والمحتوى. ممكن JSON أو CSV أو كود أو تقرير Markdown."),
      placeholder: t("مثال: ملف JSON فيه 20 سؤال ثقافة عامة مع الإجابات والاختيارات…"),
      suggestions: [
        t("ملف JSON فيه 10 أسئلة ثقافية وإجاباتها"),
        t("ملف CSV بمصاريف شهرية نموذجية"),
        t("ملف HTML لصفحة هبوط لقهوة مختصة"),
        t("ملف Markdown لخطة مذاكرة أسبوعية"),
      ],
    },
    ask: {
      title: t("💬 اسأل ذكي"),
      hint: t("اكتب سؤالك وهيتحول للشات على طول."),
      placeholder: t("اكتب سؤالك…"),
      suggestions: [],
    },
  };

  const KIND_META = {
    app: { label: t("ميني أب"), cls: "kind-app", icon: "📱" },
    bot: { label: t("بوت"), cls: "kind-bot", icon: "🤖" },
    file: { label: t("ملف"), cls: "kind-file", icon: "📄" },
  };

  // ────────────────────────── أدوات ──────────────────────────

  let toastTimer = null;
  function toast(text, isError) {
    const node = $("toast");
    if (!node) return;
    node.textContent = text;
    node.classList.toggle("err", Boolean(isError));
    node.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => node.classList.remove("show"), 2600);
  }

  function setText(id, value) {
    const node = $(id);
    if (node) node.textContent = String(value);
  }

  function formatDate(iso) {
    if (!iso) return "";
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return "";
    try {
      return date.toLocaleDateString("ar-EG", { month: "short", day: "numeric" });
    } catch (err) {
      return iso.slice(0, 10);
    }
  }

  async function api(path, options) {
    const opts = options || {};
    const headers = Object.assign(
      { "X-Telegram-Init-Data": (tg && tg.initData) || "" },
      opts.headers || {}
    );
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
    if (!res.ok) {
      const message = (data && data.error) || t("حصلت مشكلة في الاتصال بالسيرفر.");
      const error = new Error(message);
      error.status = res.status;
      throw error;
    }
    return data || {};
  }

  function showBlocked(message) {
    $("state-loading").classList.add("hidden");
    $("content").classList.add("hidden");
    $("state-blocked").classList.remove("hidden");
    if (message) setText("blocked-text", message);
  }

  function showContent() {
    $("state-loading").classList.add("hidden");
    $("state-blocked").classList.add("hidden");
    $("content").classList.remove("hidden");
  }

  async function copyText(text) {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch (err) {
      /* fallback تحت */
    }
    try {
      const area = document.createElement("textarea");
      area.value = text;
      area.setAttribute("readonly", "");
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      const ok = document.execCommand("copy");
      document.body.removeChild(area);
      return ok;
    } catch (err) {
      return false;
    }
  }

  function sendToBot(payload) {
    const raw = JSON.stringify(payload);
    if (tg && typeof tg.sendData === "function") {
      tg.sendData(raw);
      if (typeof tg.close === "function") {
        setTimeout(() => {
          try {
            tg.close();
          } catch (err) {
            /* تجاهل */
          }
        }, 120);
      }
      return true;
    }
    toast(t("افتح التطبيق من جوه تيليجرام عشان تبعت الطلب."), true);
    return false;
  }

  // ────────────────────────── الرسم ──────────────────────────

  function renderMe(me) {
    const name = (me.user && (me.user.first_name || me.user.username)) || t("يا صديقي");
    const greeting = t("أهلًا بيك");
    setText("greeting", greeting + " 👋");
    setText("user-name", name === "معاينة" ? t(name) : name); // i18n-ignore (اسم حساب مش نص واجهة)
    setText("credits-num", me.credits);
    setText("used-total", me.used_total);
    setText("reward-inline", me.referral_credits);
    setText("reward-big", me.referral_credits);
    setText("stat-invited", me.invited_count);
    setText("stat-rewards", me.referral_count);
    setText("stat-credits", me.credits);
    setText("facts-count-pill", me.facts_count);
    setText("projects-count-label", me.projects_count ? me.projects_count + t(" عمل") : "");
    $("admin-badge").classList.toggle("hidden", !me.is_admin);

    // حلقة الرصيد
    const ring = $("ring-progress");
    if (ring) {
      const circumference = 2 * Math.PI * 50;
      const base = Math.max(me.credits, (me.welcome_credits || 0) + (me.referral_credits || 0), 1);
      const ratio = Math.max(0.04, Math.min(1, me.credits / base));
      ring.style.strokeDasharray = String(circumference);
      ring.style.strokeDashoffset = String(circumference * (1 - ratio));
    }

    // تكلفة الأسئلة
    const costs = me.costs || {};
    setText("cost-chat", costs.chat != null ? costs.chat : 1);
    const list = $("cost-list");
    if (list) {
      list.textContent = "";
      const order = ["chat", "vision", "file", "app", "bot"];
      const names = me.action_names || {};
      order.forEach((key) => {
        if (costs[key] == null) return;
        const li = document.createElement("li");
        const label = document.createElement("span");
        label.textContent = t(names[key] || key);
        const value = document.createElement("span");
        value.className = "cost-val";
        value.textContent = costs[key] + t(" رسالة");
        li.appendChild(label);
        li.appendChild(value);
        list.appendChild(li);
      });
    }

    // تحديث إحصاءات الدعوات في شيتس الماكير
    document.querySelectorAll(".reward-inline").forEach((node) => {
      node.textContent = me.referral_credits;
    });

    // لينك الدعوة
    setText("invite-link", me.invite_link || "—");

    // بانر القناة
    const banner = $("channel-banner");
    const needsChannel = me.channel && me.channel.required && !me.channel.ok;
    banner.classList.toggle("hidden", !needsChannel);
    if (needsChannel) {
      const link = $("channel-link");
      if (me.channel.url) {
        link.href = me.channel.url;
        link.classList.remove("hidden");
      } else {
        link.classList.add("hidden");
      }
    }

    // زر الأدمن في الفوتر؟ (مش مطلوب هنا)
  }

  function renderFacts() {
    const list = $("facts-list");
    const empty = $("facts-empty");
    const facts = state.facts || [];
    list.textContent = "";
    empty.classList.toggle("hidden", facts.length > 0);
    setText("facts-count-pill", facts.length);
    if (state.me) {
      state.me.facts_count = facts.length;
      setText("facts-count-pill", facts.length);
    }
    facts.forEach((item) => {
      const row = document.createElement("div");
      row.className = "list-item";

      const text = document.createElement("div");
      text.className = "fact-text";
      text.textContent = item.fact;

      const del = document.createElement("button");
      del.type = "button";
      del.className = "del-btn";
      del.setAttribute("aria-label", t("مسح الحقيقة"));
      del.textContent = "🗑️";
      del.addEventListener("click", () => deleteFact(item));

      row.appendChild(text);
      row.appendChild(del);
      list.appendChild(row);
    });
  }

  function renderProjects() {
    const list = $("projects-list");
    const empty = $("projects-empty");
    const projects = state.projects || [];
    list.textContent = "";
    empty.classList.toggle("hidden", projects.length > 0);
    projects.forEach((project) => {
      const meta = KIND_META[project.kind] || { label: project.kind, cls: "kind-app", icon: "📄" };
      const card = document.createElement("div");
      card.className = "list-item project-card";

      const top = document.createElement("div");
      top.className = "project-top";
      const badge = document.createElement("span");
      badge.className = "kind " + meta.cls;
      badge.textContent = meta.icon + " " + meta.label;
      const date = document.createElement("span");
      date.className = "project-date";
      date.textContent = formatDate(project.created_at);
      top.appendChild(badge);
      top.appendChild(date);

      const title = document.createElement("div");
      title.className = "project-title";
      title.textContent = project.title || t("بدون عنوان");

      const metaRow = document.createElement("div");
      metaRow.className = "project-meta";
      const file = document.createElement("code");
      file.textContent = project.filename || "";
      metaRow.appendChild(file);

      if (project.kind === "app" && project.url) {
        const open = document.createElement("a");
        open.className = "project-open";
        open.href = project.url;
        open.target = "_blank";
        open.rel = "noopener";
        open.textContent = t("👁️ معاينة");
        metaRow.appendChild(open);
      }

      card.appendChild(top);
      card.appendChild(title);
      card.appendChild(metaRow);
      list.appendChild(card);
    });
  }

  // ────────────────────────── جلب البيانات ──────────────────────────

  async function loadMe() {
    const me = await api("/api/me");
    state.me = me;
    if (typeof state.onMe === "function") state.onMe(me);
    state.me = me;
    renderMe(me);
    return me;
  }

  async function loadFacts(force) {
    if (state.loaded.facts && !force) return;
    const data = await api("/api/me/facts");
    state.facts = data.facts || [];
    state.loaded.facts = true;
    renderFacts();
  }

  async function loadProjects(force) {
    if (state.loaded.projects && !force) return;
    const data = await api("/api/me/projects");
    state.projects = data.projects || [];
    state.loaded.projects = true;
    renderProjects();
  }

  async function deleteFact(item) {
    const ok =
      tg && typeof tg.showConfirm === "function"
        ? await new Promise((resolve) => tg.showConfirm(t("أمسح الحقيقة دي من ذاكرة البوت؟"), resolve))
        : window.confirm(t("أمسح الحقيقة دي من ذاكرة البوت؟"));
    if (!ok) return;
    try {
      await api("/api/me/facts/" + encodeURIComponent(item.id), { method: "DELETE" });
      state.facts = state.facts.filter((row) => row.id !== item.id);
      renderFacts();
      if (state.me) {
        state.me.facts_count = state.facts.length;
        setText("facts-count-pill", state.facts.length);
      }
      toast(t("اتمسحت الحقيقة 🧹"));
    } catch (err) {
      toast(err.message || t("مش قادر أمسح الحقيقة."), true);
    }
  }

  async function addFact() {
    const input = $("fact-input");
    const fact = (input.value || "").trim();
    if (!fact) {
      toast(t("اكتب الحاجة اللي تحب أفتكرها الأول."), true);
      input.focus();
      return;
    }
    const btn = $("fact-add");
    btn.disabled = true;
    try {
      const res = await api("/api/me/facts", { method: "POST", body: { fact } });
      input.value = "";
      state.facts.unshift({ id: res.id, fact });
      renderFacts();
      toast(t("اتحفظت في الذاكرة 🧠"));
    } catch (err) {
      toast(err.message || t("مش قادر أحفظ الحقيقة."), true);
    } finally {
      btn.disabled = false;
    }
  }

  async function refreshAll(showToast) {
    if (state.busy) return;
    state.busy = true;
    const btn = $("refresh-btn");
    if (btn) btn.classList.add("spinning");
    try {
      await loadMe();
      state.loaded.facts = false;
      state.loaded.projects = false;
      if (state.activeTab === "facts") await loadFacts(true);
      if (state.activeTab === "projects") await loadProjects(true);
      if (showToast) toast(t("تم التحديث ✨"));
    } catch (err) {
      handleError(err);
    } finally {
      state.busy = false;
      if (btn) btn.classList.remove("spinning");
    }
  }

  function handleError(err) {
    if (err && err.status === 401) {
      showBlocked(t("افتح التطبيق من جوه بوت «ذكي» على تيليجرام عشان أتأكد من حسابك."));
      return;
    }
    if (err && err.status === 403) {
      showBlocked(err.message || t("حسابك موقوف."));
      return;
    }
    toast((err && err.message) || t("حصلت مشكلة، جرّب تاني."), true);
  }

  // ────────────────────────── التذكيرات ──────────────────────────

  function formatDue(iso) {
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return String(iso || "");
    try {
      return date.toLocaleString("ar-EG", {
        day: "2-digit",
        month: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch (err) {
      return date.toISOString().slice(0, 16).replace("T", " ");
    }
  }

  function renderReminders() {
    const list = $("reminders-list");
    const empty = $("reminders-empty");
    const rows = state.reminders || [];
    list.textContent = "";
    empty.classList.toggle("hidden", rows.length > 0);
    setText("reminders-count-pill", rows.length);
    rows.forEach((item) => {
      const row = document.createElement("div");
      row.className = "list-item";

      const text = document.createElement("div");
      text.className = "fact-text";
      text.textContent = item.text;

      const when = document.createElement("div");
      when.className = "muted small";
      when.textContent = "⏰ " + formatDue(item.due_at);
      text.appendChild(when);

      const del = document.createElement("button");
      del.type = "button";
      del.className = "del-btn";
      del.setAttribute("aria-label", t("مسح التذكير"));
      del.textContent = "🗑️";
      del.addEventListener("click", () => deleteReminder(item));

      row.appendChild(text);
      row.appendChild(del);
      list.appendChild(row);
    });
  }

  async function loadReminders(force) {
    if (state.loaded.reminders && !force) return;
    const data = await api("/api/me/reminders");
    state.reminders = data.reminders || [];
    state.loaded.reminders = true;
    renderReminders();
  }

  async function addReminder() {
    const input = $("reminder-input");
    const whenInput = $("reminder-when");
    const text = (input.value || "").trim();
    if (!text) {
      toast(t("اكتب التذكير الأول."), true);
      input.focus();
      return;
    }
    if (!whenInput.value) {
      toast(t("حدد ميعاد التذكير."), true);
      whenInput.focus();
      return;
    }
    const due = new Date(whenInput.value);
    if (Number.isNaN(due.getTime()) || due.getTime() <= Date.now()) {
      toast(t("الميعاد لازم يكون في المستقبل."), true);
      return;
    }
    const btn = $("reminder-add");
    btn.disabled = true;
    try {
      const res = await api("/api/me/reminders", {
        method: "POST",
        body: { text, due_at: due.toISOString() },
      });
      state.reminders.push(res.reminder);
      state.reminders.sort((a, b) => new Date(a.due_at) - new Date(b.due_at));
      input.value = "";
      renderReminders();
      toast(t("تمام، هنفكّرك في الميعاد ⏰"));
    } catch (err) {
      toast(err.message || t("مش قادر أحفظ التذكير."), true);
    } finally {
      btn.disabled = false;
    }
  }

  async function deleteReminder(item) {
    const ok =
      tg && typeof tg.showConfirm === "function"
        ? await new Promise((resolve) => tg.showConfirm(t("أمسح التذكير ده؟"), resolve))
        : window.confirm(t("أمسح التذكير ده؟"));
    if (!ok) return;
    try {
      await api("/api/me/reminders/" + encodeURIComponent(item.id), { method: "DELETE" });
      state.reminders = state.reminders.filter((row) => row.id !== item.id);
      renderReminders();
      toast(t("اتمسح التذكير 🧹"));
    } catch (err) {
      toast(err.message || t("مش قادر أمسح التذكير."), true);
    }
  }

  document.addEventListener("langchange", function (event) {
    try {
      const lang = (event && event.detail) || (window.ZI18N ? ZI18N.getLang() : "ar");
      api("/api/lang", { method: "POST", body: { lang: lang } }).catch(function () {});
    } catch (err) {
      /* مزامنة اللغة اختيارية */
    }
    try {
      renderFacts();
      renderProjects();
      renderReminders();
      if (state.me) renderMe(state.me);
      if (state.me && typeof state.onMe === "function") state.onMe(state.me);
      if (window.ZI18N) window.ZI18N.apply(document.body);
    } catch (err) {
      /* الترجمة مش بتكسر التطبيق */
    }
  });

  // ────────────────────────── التابات ──────────────────────────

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
    try {
      if (name === "facts") await loadFacts(false);
      if (name === "projects") await loadProjects(false);
      if (name === "reminders") await loadReminders(false);
    } catch (err) {
      handleError(err);
    }
  }

  // ────────────────────────── الشيت (الطلب السريع) ──────────────────────────

  function openSheet(type) {
    const meta = MAKER_META[type] || MAKER_META.app;
    state.sheetType = type;
    setText("sheet-title", meta.title);
    setText("sheet-hint", meta.hint);
    const input = $("sheet-input");
    input.value = "";
    input.placeholder = meta.placeholder;
    const suggestions = $("sheet-suggestions");
    suggestions.textContent = "";
    (meta.suggestions || []).forEach((text) => {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "chip";
      chip.textContent = text;
      chip.addEventListener("click", () => {
        input.value = text;
        input.focus();
      });
      suggestions.appendChild(chip);
    });
    $("sheet").classList.remove("hidden");
    setTimeout(() => input.focus(), 60);
  }

  function closeSheet() {
    $("sheet").classList.add("hidden");
  }

  function submitSheet() {
    const text = ($("sheet-input").value || "").trim();
    if (!text) {
      toast(t("اكتب وصف الطلب الأول."), true);
      $("sheet-input").focus();
      return;
    }
    sendToBot({ type: state.sheetType, text });
  }

  // ────────────────────────── الأحداث ──────────────────────────

  function bindEvents() {
    document.querySelectorAll(".tab").forEach((tab) => {
      tab.addEventListener("click", () => switchTab(tab.dataset.tab));
    });

    document.querySelectorAll(".maker").forEach((btn) => {
      btn.addEventListener("click", () => openSheet(btn.dataset.maker));
    });

    document.querySelectorAll("[data-suggest]").forEach((chip) => {
      chip.addEventListener("click", async () => {
        if (state.activeTab !== "home") await switchTab("home");
        const input = $("ask-input");
        input.value = chip.dataset.suggest || "";
        input.focus();
        input.scrollIntoView({ behavior: "smooth", block: "center" });
      });
    });

    // السؤال الرئيسي — بيتبعت للسيرفر والرد بيظهر هنا
    const askInput = $("ask-input");
    const askChat = $("ask-chat");
    let asking = false;

    function bubble(role, text) {
      if (!askChat) return null;
      const row = document.createElement("div");
      row.className = "bubble-row " + (role === "me" ? "me" : "bot");
      const el = document.createElement("div");
      el.className = "bubble";
      el.textContent = text;
      row.appendChild(el);
      askChat.appendChild(row);
      askChat.scrollTop = askChat.scrollHeight;
      return row;
    }

    function typingBubble() {
      if (!askChat) return null;
      const row = document.createElement("div");
      row.className = "bubble-row bot typing-row";
      row.innerHTML = '<div class="bubble typing"><span></span><span></span><span></span></div>';
      askChat.appendChild(row);
      askChat.scrollTop = askChat.scrollHeight;
      return row;
    }

    const sendAsk = async () => {
      const text = (askInput.value || "").trim();
      if (!text) {
        toast(t("اكتب سؤالك الأول."), true);
        askInput.focus();
        return;
      }
      if (asking) return;
      asking = true;
      const btn = $("ask-send");
      btn.classList.add("busy");
      askInput.value = "";
      bubble("me", text);
      const pending = typingBubble();
      try {
        const data = await api("/api/ask", { method: "POST", body: { text } });
        if (pending) pending.remove();
        bubble("bot", data.answer || "");
        if (typeof data.credits === "number") {
          const el = $("credits-value");
          if (el) el.textContent = String(data.credits);
        }
      } catch (err) {
        if (pending) pending.remove();
        bubble("bot", "⚠️ " + ((err && err.message) || t("حصلت مشكلة.")));
      } finally {
        asking = false;
        btn.classList.remove("busy");
        askInput.focus();
      }
    };
    $("ask-send").addEventListener("click", sendAsk);
    askInput.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        sendAsk();
      }
    });

    // ── الأوضاع (الشخصيات) ──
    const modeBtn = $("mode-current");
    const modeRow = $("mode-row");
    let modeMenu = null;

    function renderMode(mode, modes) {
      const list = modes || state.modes || [];
      const info = list.find((item) => item.key === mode);
      if (modeBtn) {
        modeBtn.dataset.mode = mode;
        modeBtn.textContent = info ? info.emoji + " " + t(info.label) : t("🌐 عام");
      }
      if (modeMenu) {
        modeMenu.querySelectorAll(".chip").forEach((chip) => {
          chip.classList.toggle("active", chip.dataset.mode === mode);
        });
      }
    }

    function buildModeMenu(modes) {
      if (!modeRow) return;
      if (modeMenu) {
        const chips = modeMenu.querySelectorAll(".chip");
        modes.forEach((item, index) => {
          const chip = chips[index];
          if (!chip) return;
          chip.textContent = item.emoji + " " + t(item.label);
          chip.title = t(item.hint || "");
        });
        return;
      }
      modeMenu = document.createElement("div");
      modeMenu.className = "mode-menu";
      modeMenu.hidden = true;
      modes.forEach((item) => {
        const chip = document.createElement("button");
        chip.type = "button";
        chip.className = "chip";
        chip.dataset.mode = item.key;
        chip.textContent = item.emoji + " " + t(item.label);
        chip.title = t(item.hint || "");
        chip.addEventListener("click", async () => {
          try {
            await api("/api/mode", { method: "POST", body: { mode: item.key } });
            renderMode(item.key, modes);
            toast(tf("الوضع بقى: {mode}", { mode: t(item.label) }));
          } catch (err) {
            toast((err && err.message) || t("مش قادر أغيّر الوضع."), true);
          }
        });
        modeMenu.appendChild(chip);
      });
      modeRow.appendChild(modeMenu);
    }

    if (modeBtn) {
      modeBtn.addEventListener("click", () => {
        if (!modeMenu) return;
        modeMenu.hidden = !modeMenu.hidden;
      });
    }

    state.onMe = (me) => {
      state.modes = me.modes || [];
      buildModeMenu(state.modes);
      renderMode(me.mode || "general", state.modes);
      buildLibrary(me.prompts || []);
    };
    if (state.me) state.onMe(state.me);

    // ── مكتبة البرومبتات ──
    function buildLibrary(items) {
      const wrap = $("library-chips");
      if (!wrap) return;
      wrap.textContent = "";
      wrap.dataset.ready = "1";
      items.forEach((item) => {
        const chip = document.createElement("button");
        chip.type = "button";
        chip.className = "chip";
        chip.textContent = item.emoji + " " + t(item.title);
        chip.addEventListener("click", () => {
          if (state.activeTab !== "home") switchTab("home");
          const input = $("ask-input");
          input.value = item.prompt;
          input.focus();
          input.scrollIntoView({ behavior: "smooth", block: "center" });
          toast(t("كمّل التفاصيل بعد البرومبت ✍️"));
        });
        wrap.appendChild(chip);
      });
    }

    // زر زوّد رصيدك
    $("hero-invite-btn").addEventListener("click", () => switchTab("invite"));

    // الذاكرة
    $("fact-add").addEventListener("click", addFact);
    $("fact-input").addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        addFact();
      }
    });

    // التذكيرات
    $("reminder-add").addEventListener("click", addReminder);
    $("reminder-input").addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        addReminder();
      }
    });
    if ($("reminder-when") && !$("reminder-when").value) {
      const soon = new Date(Date.now() + 60 * 60 * 1000);
      const pad = (n) => String(n).padStart(2, "0");
      $("reminder-when").value =
        soon.getFullYear() +
        "-" +
        pad(soon.getMonth() + 1) +
        "-" +
        pad(soon.getDate()) +
        "T" +
        pad(soon.getHours()) +
        ":" +
        pad(soon.getMinutes());
    }

    // الدعوات
    $("copy-link").addEventListener("click", async () => {
      const link = state.me && state.me.invite_link;
      if (!link) return;
      const ok = await copyText(link);
      toast(ok ? t("اتنسخ لينك الدعوة ✅") : t("مش قادر أنسخ — اضغط مطولًا على اللينك."), !ok);
    });
    $("share-btn").addEventListener("click", async () => {
      const share = state.me && state.me.share_url;
      if (!share) return;
      if (tg && typeof tg.openTelegramLink === "function") {
        tg.openTelegramLink(share);
      } else {
        window.open(share, "_blank", "noopener");
      }
    });

    // الشيت
    $("sheet-close").addEventListener("click", closeSheet);
    $("sheet-send").addEventListener("click", submitSheet);
    $("sheet").addEventListener("click", (event) => {
      if (event.target === $("sheet")) closeSheet();
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") closeSheet();
    });

    // تحديث
    $("refresh-btn").addEventListener("click", () => refreshAll(true));
  }

  // ────────────────────────── الإقلاع ──────────────────────────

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

    if (!tg || !tg.initData) {
      showBlocked(
        t("التطبيق ده بيشتغل جوه بوت «ذكي» على تيليجرام عشان يتحقق من حسابك بأمان. ") +
          t("ارجع للبوت واضغط زر «📱 افتح تطبيق ذكي» أو زر القائمة.")
      );
      return;
    }

    bindEvents();

    try {
      await loadMe();
    } catch (err) {
      handleError(err);
      if (!err || err.status !== 401) {
        showBlocked(t("مش قادر أوصل للسيرفر دلوقتي. اقفل التطبيق وجرّب تاني."));
      }
      return;
    }

    showContent();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
