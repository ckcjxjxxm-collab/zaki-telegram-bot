/* ذكي — طبقة الترجمة (عربي/إنجليزي) للتطبيق المصغّر ولوحة الأدمن.
   العربي هو الافتراضي. الترجمة بتشتغل بمطابقة النص العربي نفسه، فمفيش مفاتيح تتوه.
   الاستخدام:
     ZI18N.t("نص عربي")            → النص بلغة المستخدم الحالية
     ZI18N.setLang("en" | "ar")    → تبديل اللغة + dir/lang على <html>
     ZI18N.apply(el)               → يترجم شجرة عناصر (بيتنده تلقائيًا بعد التحميل)
*/
(function () {
  "use strict";

  var DICT = { "(سؤال أو صورة أو بناء تطبيق).": "(a question, a photo, or building an app).", "2 رسالة": "2 messages", "4 رسائل": "4 messages", "JSON · MD · كود…": "JSON · MD · code…", "أقسام التطبيق": "App sections", "أهلًا بيك 👋": "Welcome 👋", "أي حاجة تضيفها هنا البوت هيفتكرها في محادثاته الجاية.": "Anything you add here, the bot remembers in later chats.", "إحالة ناجحة": "successful referral", "إرسال": "Send", "إغلاق": "Close", "ابعت اللينك": "Send link", "ابعت صورة أو ملف للبوت في الشات — هيقراه ويحلله ويخصم التكلفة المناسبة.": "Send a photo or file to the bot in chat — it reads and analyses it, and charges the right cost.", "احفظ": "Save", "اختار برومبت واكتب التفاصيل بعده — الطلب بيتكوّن كامل لوحده.": "Pick a prompt and add the details after it — the full request builds itself.", "ادعُ صحابك واكسب رسايل": "Invite friends, earn messages", "ارجع للرئيسية واطلب أول ميني أب أو بوت.": "Go back home and request your first mini app or bot.", "اسأل ذكي": "Ask Zaki", "استخدمت": "used", "اشترك الآن": "Subscribe now", "اصنع حاجة جديدة ✨": "Make something new ✨", "اطلب من ذكي": "Ask Zaki", "افتح التطبيق من جوه تيليجرام": "Open the app inside Telegram", "اكتب التذكير وحدد الميعاد — البوت هيبعتلك رسالة في وقته.": "Write the reminder and pick a time — the bot messages you when it is due.", "اكتب الوصف هنا…": "Write the description here…", "اكتب تذكير وحدد ميعاد واضغط «ذكّرني».": "Write a reminder, pick a time and tap “Remind me”.", "اكتب سؤالك والرد هيظهر هنا على طول جوه التطبيق.": "Type your question and the answer shows up right here in the app.", "البوت يبنيها في ثواني": "the bot builds it in seconds", "التطبيق ده بيشتغل جوه بوت «ذكي» على تيليجرام عشان يتحقق من حسابك بأمان. ارجع للبوت واضغط زر «📱 افتح تطبيق ذكي» أو زر القائمة.": "This app runs inside the “Zaki” bot on Telegram so it can verify your account safely. Go back to the bot and tap “📱 Open the Zaki app” or the menu button.", "التكلفة:": "Cost:", "الميعاد بتوقيت جهازك · أقصى مدة 30 يوم": "Time is on your device's clock · up to 30 days", "الوضع:": "Mode:", "بوت تيليجرام": "Telegram bot", "بيتحسب إزاي؟": "How is it counted?", "تحديث": "Refresh", "تطبيق ويب كامل": "Full web app", "تكلفة العمليات": "Action costs", "تنزل في رصيدك فورًا! 🎉": "lands in your balance instantly! 🎉", "جاري تجهيز مركز التحكم…": "Preparing the control center…", "جرّب تقول للبوت": "Try telling the bot", "ذكي": "Zaki", "ذكي · مساعد ذكاء اصطناعي — كل حاجة بتتم جوه تيليجرام": "Zaki · AI assistant — everything happens inside Telegram", "ذكي — مركز التحكم": "Zaki — Control center", "ذكّرني": "Remind me", "رسالة": "message", "رسالة لحد دلوقتي": "messages so far", "رصيدك الحالي": "Your balance", "زوّد رصيدك": "Top up", "صاحب دعوته": "friend invited", "صاحبك يبدأ البوت": "your friend starts the bot", "ضيف أول حقيقة عنك فوق.": "Add your first fact above.", "كود aiogram كامل": "Full aiogram code", "لأصحابك على تيليجرام أو واتساب.": "to friends on Telegram or WhatsApp.", "لسه معملتش أي حاجة.": "You have not made anything yet.", "لسه مفيش حاجات محفوظة.": "Nothing saved yet.", "لكل صاحب جديد يشترك ويستخدم البوت": "for every friend who joins and uses the bot", "لينك الدعوة بتاعك": "Your invite link", "مثال: أنا اسمي أحمد وبحب القهوة السادة": "e.g. My name is Ahmed and I like plain coffee", "مثال: اتصل بالدكتور بكرة الصبح": "e.g. Call the doctor tomorrow morning", "مثال: اشرح لي الفرق بين الذكاء الاصطناعي والتعلم الآلي ببساطة…": "e.g. Explain the difference between AI and machine learning simply…", "مساعدك الذكي": "Your AI assistant", "مفيش تذكيرات لسه.": "No reminders yet.", "مكتبة البرومبتات": "Prompt library", "ملف جاهز": "Ready-made file", "من اللينك ويشترك في القناة (لو مطلوبة).": "from the link and joins the channel (if required).", "ميني أب": "Mini app", "نسخ اللينك": "Copy link", "يعمل أول عملية ناجحة": "completes their first successful action", "⏰ التذكيرات": "⏰ Reminders", "⏰ تذكيراتك": "⏰ Your reminders", "⭐ أدمن": "⭐ Admin", "🌍 ترجمة": "🌍 Translate", "🌐 عام": "🌐 General", "🎁 الدعوات": "🎁 Invites", "🎁 كل صاحب تدعوه:": "🎁 Every friend you invite:", "🏠 الرئيسية": "🏠 Home", "🐞 راجع كود": "🐞 Review code", "💬 محادثة فورية": "💬 Live chat", "📁 آخر أعمالك": "📁 Your latest work", "📁 أعمالي": "📁 My work", "📚 12 برومبت": "📚 12 prompts", "📚 خطة مذاكرة": "📚 Study plan", "📢 لازم تكون مشترك في قناة البوت علشان تستخدمه.": "📢 You must join the bot's channel to use it.", "📤 شارك اللينك مع صحابك": "📤 Share the link with friends", "📰 ملخص أخبار التقنية": "📰 Tech news summary", "🔋 بالرسائل": "🔋 in messages", "🚀 ابعت الطلب للبوت": "🚀 Send the request to the bot", "🧠 الذاكرة": "🧠 Memory", "🧠 ذاكرة ذكي عنك": "🧠 What Zaki knows about you", "آلة حاسبة للراتب المصري بالضرايب والتأمينات": "Egyptian salary calculator with taxes and insurance", "أمسح التذكير ده؟": "Delete this reminder?", "أمسح الحقيقة دي من ذاكرة البوت؟": "Delete this fact from the bot's memory?", "أهلًا بيك": "Welcome", "اتحفظت في الذاكرة 🧠": "Saved to memory 🧠", "اتمسح التذكير 🧹": "Reminder deleted 🧹", "اتمسحت الحقيقة 🧹": "Fact deleted 🧹", "اتنسخ لينك الدعوة ✅": "Invite link copied ✅", "ارجع للبوت واضغط زر «📱 افتح تطبيق ذكي» أو زر القائمة.": "Go back to the bot and tap “📱 Open the Zaki app” or the menu button.", "افتح التطبيق من جوه بوت «ذكي» على تيليجرام عشان أتأكد من حسابك.": "Open the app inside the “Zaki” bot on Telegram so I can verify your account.", "افتح التطبيق من جوه تيليجرام عشان تبعت الطلب.": "Open the app inside Telegram to send the request.", "اكتب التذكير الأول.": "Write the reminder first.", "اكتب الحاجة اللي تحب أفتكرها الأول.": "Write what you want me to remember first.", "اكتب سؤالك الأول.": "Type your question first.", "اكتب سؤالك وهيتحول للشات على طول.": "Type your question and it goes straight to the chat.", "اكتب سؤالك…": "Type your question…", "اكتب وصف الطلب الأول.": "Write the request description first.", "التطبيق ده بيشتغل جوه بوت «ذكي» على تيليجرام عشان يتحقق من حسابك بأمان.": "This app runs inside the “Zaki” bot on Telegram to verify your account safely.", "الميعاد لازم يكون في المستقبل.": "The time must be in the future.", "الوضع بقى:": "Mode is now:", "اوصف البوت: بيعمل إيه؟ بيرد إزاي؟ محتاج أوامر إيه؟ هيرجعلك كود Python كامل (aiogram 3).": "Describe the bot: what it does, how it replies, which commands it needs. You get full Python code (aiogram 3).", "اوصف التطبيق اللي عايزه بالتفصيل: الوظائف، الشكل، وأي حسابات أو أدوات. ذكي هيبني ملف HTML كامل بمعاينة ولينك.": "Describe the app in detail: features, look, any accounts or tools. Zaki builds a full HTML file with a preview and a link.", "اوصف الملف المطلوب: النوع والمحتوى. ممكن JSON أو CSV أو كود أو تقرير Markdown.": "Describe the file you want: type and content. JSON, CSV, code or a Markdown report.", "بدون عنوان": "Untitled", "بوت": "Bot", "بوت ألعاب أسئلة وثقافة مع نقاط": "Quiz and trivia game bot with scores", "بوت حفظ ملاحظات ومهام بأوامر": "Notes and tasks bot with commands", "بوت رد تلقائي على العملاء بردود جاهزة": "Auto-reply bot for customers with canned answers", "بوت يرسل رسالة ترحيب لأي عضو جديد": "Bot that welcomes every new member", "تم التحديث ✨": "Updated ✨", "تمام، هنفكّرك في الميعاد ⏰": "Done, I will remind you on time ⏰", "حاسبة تقسيمة فاتورة الأكل بين الأصحاب": "Bill splitter for food with friends", "حدد ميعاد التذكير.": "Pick a reminder time.", "حسابك موقوف.": "Your account is suspended.", "حصلت مشكلة في الاتصال بالسيرفر.": "There was a connection problem with the server.", "حصلت مشكلة.": "Something went wrong.", "حصلت مشكلة، جرّب تاني.": "Something went wrong, try again.", "سبحة إلكترونية بتصميم أنيق وعدّاد وأذكار": "Elegant digital tasbih with counter and adhkar", "عمل": "action", "قائمة مهام يومية مع حفظ تلقائي": "Daily task list with autosave", "كمّل التفاصيل بعد البرومبت ✍️": "Add the details after the prompt ✍️", "مثال: بوت لإدارة حجز مواعيد عيادة، بيعرض الأوقات المتاحة ويأكد الحجز…": "e.g. A bot for clinic appointments that shows available slots and confirms the booking…", "مثال: تطبيق آلة حاسبة للراتب المصري بيحسب الضرايب والتأمينات ويعرض النتيجة برسم بسيط…": "e.g. An Egyptian salary calculator with taxes, insurance and a simple chart…", "مثال: ملف JSON فيه 20 سؤال ثقافة عامة مع الإجابات والاختيارات…": "e.g. A JSON file with 20 general-knowledge questions, answers and options…", "مسح التذكير": "Delete reminder", "مسح الحقيقة": "Delete fact", "مش قادر أحفظ التذكير.": "Could not save the reminder.", "مش قادر أحفظ الحقيقة.": "Could not save the fact.", "مش قادر أغيّر الوضع.": "Could not change the mode.", "مش قادر أمسح التذكير.": "Could not delete the reminder.", "مش قادر أمسح الحقيقة.": "Could not delete the fact.", "مش قادر أنسخ — اضغط مطولًا على اللينك.": "Could not copy — long-press the link.", "مش قادر أوصل للسيرفر دلوقتي. اقفل التطبيق وجرّب تاني.": "Cannot reach the server right now. Close the app and try again.", "ملف": "File", "ملف CSV بمصاريف شهرية نموذجية": "CSV of typical monthly expenses", "ملف HTML لصفحة هبوط لقهوة مختصة": "HTML landing page for a specialty coffee shop", "ملف JSON فيه 10 أسئلة ثقافية وإجاباتها": "JSON with 10 trivia questions and their answers", "ملف Markdown لخطة مذاكرة أسبوعية": "Markdown weekly study plan", "يا صديقي": "my friend", "👁️ معاينة": "👁️ Preview", "💬 اسأل ذكي": "💬 Ask Zaki", "📄 اطلب ملف جاهز": "📄 Request a ready-made file", "📱 اطلب ميني أب جديد": "📱 Request a new mini app", "🤖 اطلب بوت تيليجرام جديد": "🤖 Request a new Telegram bot" };

  var LS_KEY = "zaki_lang";
  var lang = "ar";
  try {
    var saved = localStorage.getItem(LS_KEY);
    if (saved === "en" || saved === "ar") lang = saved;
  } catch (e) {}

  function norm(text) {
    return String(text == null ? "" : text).replace(/\s+/g, " ").trim();
  }

  var originals = new WeakMap();
  var SKIP = { SCRIPT: 1, STYLE: 1, CODE: 1, PRE: 1, TEXTAREA: 1 };

  function t(text) {
    if (lang === "ar") return text;
    var hit = DICT[norm(text)];
    return hit === undefined ? text : hit;
  }

  function translateTextNode(node) {
    var parent = node.parentNode;
    if (parent && SKIP[parent.nodeName]) return;
    if (parent && parent.closest && parent.closest("[data-no-i18n]")) return;
    if (!originals.has(node)) originals.set(node, node.nodeValue);
    var base = originals.get(node);
    if (lang === "ar") {
      if (node.nodeValue !== base) node.nodeValue = base;
      return;
    }
    var hit = DICT[norm(base)];
    if (hit === undefined) return;
    var lead = (base.match(/^\s*/) || [""])[0];
    var trail = (base.match(/\s*$/) || [""])[0];
    node.nodeValue = lead + hit + trail;
  }

  function translateAttrs(el) {
    ["placeholder", "aria-label", "title", "alt"].forEach(function (attr) {
      if (!el.hasAttribute || !el.hasAttribute(attr)) return;
      var store = "i18n" + attr.replace(/-/g, "");
      if (!el.dataset[store]) el.dataset[store] = el.getAttribute(attr);
      var base = el.dataset[store];
      var hit = DICT[norm(base)];
      el.setAttribute(attr, lang === "ar" || hit === undefined ? base : hit);
    });
  }

  function apply(root) {
    var scope = root || document.body;
    if (!scope) return;
    var walker = document.createTreeWalker(scope, NodeFilter.SHOW_TEXT, null);
    var nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    nodes.forEach(translateTextNode);
    if (scope.querySelectorAll) {
      scope.querySelectorAll("[placeholder],[aria-label],[title],[alt]").forEach(translateAttrs);
    }
    if (scope.hasAttribute && scope.hasAttribute("placeholder")) translateAttrs(scope);
  }

  function syncToggle() {
    var btn = document.getElementById("lang-toggle");
    if (!btn) return;
    btn.textContent = lang === "ar" ? "EN" : "ع";
    btn.setAttribute("aria-label", lang === "ar" ? "Switch to English" : "التبديل للعربية");
    btn.setAttribute("title", lang === "ar" ? "Switch to English" : "التبديل للعربية");
  }

  function setLang(next) {
    lang = next === "en" ? "en" : "ar";
    try {
      localStorage.setItem(LS_KEY, lang);
    } catch (e) {}
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
    apply(document.body);
    syncToggle();
    document.dispatchEvent(new CustomEvent("langchange", { detail: lang }));
    return lang;
  }

  function wireToggle() {
    var btn = document.getElementById("lang-toggle");
    if (!btn || btn.dataset.wired) return;
    btn.dataset.wired = "1";
    btn.addEventListener("click", function () {
      setLang(lang === "ar" ? "en" : "ar");
    });
    syncToggle();
  }

  document.documentElement.lang = lang;
  document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";

  function boot() {
    apply(document.body);
    wireToggle();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }

  window.ZI18N = {
    t: t,
    apply: apply,
    setLang: setLang,
    getLang: function () {
      return lang;
    },
    sync: function () {
      apply(document.body);
      syncToggle();
    },
    DICT: DICT,
  };
})();
