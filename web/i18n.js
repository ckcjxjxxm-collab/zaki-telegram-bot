/* ذكي — طبقة الترجمة (عربي/إنجليزي) للتطبيق المصغّر ولوحة الأدمن.
   العربي هو الافتراضي. الترجمة بتشتغل بمطابقة النص العربي نفسه، فمفيش مفاتيح تتوه.
   الاستخدام:
     ZI18N.t("نص عربي")            → النص بلغة المستخدم الحالية
     ZI18N.setLang("en" | "ar")    → تبديل اللغة + dir/lang على <html>
     ZI18N.apply(el)               → يترجم شجرة عناصر (بيتنده تلقائيًا بعد التحميل)
*/
(function () {
  "use strict";

  var DICT = { "(سؤال أو صورة أو بناء تطبيق).": "(a question, a photo, or building an app).", "2 رسالة": "2 messages", "4 رسائل": "4 messages", "JSON · MD · كود…": "JSON · MD · code…", "أقسام التطبيق": "App sections", "أهلًا بيك 👋": "Welcome 👋", "أي حاجة تضيفها هنا البوت هيفتكرها في محادثاته الجاية.": "Anything you add here, the bot remembers in later chats.", "إحالة ناجحة": "successful referral", "إرسال": "Send", "إغلاق": "Close", "ابعت اللينك": "Send link", "ابعت صورة أو ملف للبوت في الشات — هيقراه ويحلله ويخصم التكلفة المناسبة.": "Send a photo or file to the bot in chat — it reads and analyses it, and charges the right cost.", "احفظ": "Save", "اختار برومبت واكتب التفاصيل بعده — الطلب بيتكوّن كامل لوحده.": "Pick a prompt and add the details after it — the full request builds itself.", "ادعُ صحابك واكسب رسايل": "Invite friends, earn messages", "ارجع للرئيسية واطلب أول ميني أب أو بوت.": "Go back home and request your first mini app or bot.", "اسأل ذكي": "Ask Zaki", "استخدمت": "used", "اشترك الآن": "Subscribe now", "اصنع حاجة جديدة ✨": "Make something new ✨", "اطلب من ذكي": "Ask Zaki", "افتح التطبيق من جوه تيليجرام": "Open the app inside Telegram", "اكتب التذكير وحدد الميعاد — البوت هيبعتلك رسالة في وقته.": "Write the reminder and pick a time — the bot messages you when it is due.", "اكتب الوصف هنا…": "Write the description here…", "اكتب تذكير وحدد ميعاد واضغط «ذكّرني».": "Write a reminder, pick a time and tap “Remind me”.", "اكتب سؤالك والرد هيظهر هنا على طول جوه التطبيق.": "Type your question and the answer shows up right here in the app.", "البوت يبنيها في ثواني": "the bot builds it in seconds", "التطبيق ده بيشتغل جوه بوت «ذكي» على تيليجرام عشان يتحقق من حسابك بأمان. ارجع للبوت واضغط زر «📱 افتح تطبيق ذكي» أو زر القائمة.": "This app runs inside the “Zaki” bot on Telegram so it can verify your account safely. Go back to the bot and tap “📱 Open the Zaki app” or the menu button.", "التكلفة:": "Cost:", "الميعاد بتوقيت جهازك · أقصى مدة 30 يوم": "Time is on your device's clock · up to 30 days", "الوضع:": "Mode:", "بوت تيليجرام": "Telegram bot", "بيتحسب إزاي؟": "How is it counted?", "تحديث": "Refresh", "تطبيق ويب كامل": "Full web app", "تكلفة العمليات": "Action costs", "تنزل في رصيدك فورًا! 🎉": "lands in your balance instantly! 🎉", "جاري تجهيز مركز التحكم…": "Preparing the control center…", "جرّب تقول للبوت": "Try telling the bot", "ذكي": "Zaki", "ذكي · مساعد ذكاء اصطناعي — كل حاجة بتتم جوه تيليجرام": "Zaki · AI assistant — everything happens inside Telegram", "ذكي — مركز التحكم": "Zaki — Control center", "ذكّرني": "Remind me", "رسالة": "message", "رسالة لحد دلوقتي": "messages so far", "رصيدك الحالي": "Your balance", "زوّد رصيدك": "Top up", "صاحب دعوته": "friend invited", "صاحبك يبدأ البوت": "your friend starts the bot", "ضيف أول حقيقة عنك فوق.": "Add your first fact above.", "كود aiogram كامل": "Full aiogram code", "لأصحابك على تيليجرام أو واتساب.": "to friends on Telegram or WhatsApp.", "لسه معملتش أي حاجة.": "You have not made anything yet.", "لسه مفيش حاجات محفوظة.": "Nothing saved yet.", "لكل صاحب جديد يشترك ويستخدم البوت": "for every friend who joins and uses the bot", "لينك الدعوة بتاعك": "Your invite link", "مثال: أنا اسمي أحمد وبحب القهوة السادة": "e.g. My name is Ahmed and I like plain coffee", "مثال: اتصل بالدكتور بكرة الصبح": "e.g. Call the doctor tomorrow morning", "مثال: اشرح لي الفرق بين الذكاء الاصطناعي والتعلم الآلي ببساطة…": "e.g. Explain the difference between AI and machine learning simply…", "مساعدك الذكي": "Your AI assistant", "مفيش تذكيرات لسه.": "No reminders yet.", "مكتبة البرومبتات": "Prompt library", "ملف جاهز": "Ready-made file", "من اللينك ويشترك في القناة (لو مطلوبة).": "from the link and joins the channel (if required).", "ميني أب": "Mini app", "نسخ اللينك": "Copy link", "يعمل أول عملية ناجحة": "completes their first successful action", "⏰ التذكيرات": "⏰ Reminders", "⏰ تذكيراتك": "⏰ Your reminders", "⭐ أدمن": "⭐ Admin", "🌍 ترجمة": "🌍 Translate", "🌐 عام": "🌐 General", "🎁 الدعوات": "🎁 Invites", "🎁 كل صاحب تدعوه:": "🎁 Every friend you invite:", "🏠 الرئيسية": "🏠 Home", "🐞 راجع كود": "🐞 Review code", "💬 محادثة فورية": "💬 Live chat", "📁 آخر أعمالك": "📁 Your latest work", "📁 أعمالي": "📁 My work", "📚 12 برومبت": "📚 12 prompts", "📚 خطة مذاكرة": "📚 Study plan", "📢 لازم تكون مشترك في قناة البوت علشان تستخدمه.": "📢 You must join the bot's channel to use it.", "📤 شارك اللينك مع صحابك": "📤 Share the link with friends", "📰 ملخص أخبار التقنية": "📰 Tech news summary", "🔋 بالرسائل": "🔋 in messages", "🚀 ابعت الطلب للبوت": "🚀 Send the request to the bot", "🧠 الذاكرة": "🧠 Memory", "🧠 ذاكرة ذكي عنك": "🧠 What Zaki knows about you", "آلة حاسبة للراتب المصري بالضرايب والتأمينات": "Egyptian salary calculator with taxes and insurance", "أمسح التذكير ده؟": "Delete this reminder?", "أمسح الحقيقة دي من ذاكرة البوت؟": "Delete this fact from the bot's memory?", "أهلًا بيك": "Welcome", "اتحفظت في الذاكرة 🧠": "Saved to memory 🧠", "اتمسح التذكير 🧹": "Reminder deleted 🧹", "اتمسحت الحقيقة 🧹": "Fact deleted 🧹", "اتنسخ لينك الدعوة ✅": "Invite link copied ✅", "ارجع للبوت واضغط زر «📱 افتح تطبيق ذكي» أو زر القائمة.": "Go back to the bot and tap “📱 Open the Zaki app” or the menu button.", "افتح التطبيق من جوه بوت «ذكي» على تيليجرام عشان أتأكد من حسابك.": "Open the app inside the “Zaki” bot on Telegram so I can verify your account.", "افتح التطبيق من جوه تيليجرام عشان تبعت الطلب.": "Open the app inside Telegram to send the request.", "اكتب التذكير الأول.": "Write the reminder first.", "اكتب الحاجة اللي تحب أفتكرها الأول.": "Write what you want me to remember first.", "اكتب سؤالك الأول.": "Type your question first.", "اكتب سؤالك وهيتحول للشات على طول.": "Type your question and it goes straight to the chat.", "اكتب سؤالك…": "Type your question…", "اكتب وصف الطلب الأول.": "Write the request description first.", "التطبيق ده بيشتغل جوه بوت «ذكي» على تيليجرام عشان يتحقق من حسابك بأمان.": "This app runs inside the “Zaki” bot on Telegram to verify your account safely.", "الميعاد لازم يكون في المستقبل.": "The time must be in the future.", "الوضع بقى:": "Mode is now:", "اوصف البوت: بيعمل إيه؟ بيرد إزاي؟ محتاج أوامر إيه؟ هيرجعلك كود Python كامل (aiogram 3).": "Describe the bot: what it does, how it replies, which commands it needs. You get full Python code (aiogram 3).", "اوصف التطبيق اللي عايزه بالتفصيل: الوظائف، الشكل، وأي حسابات أو أدوات. ذكي هيبني ملف HTML كامل بمعاينة ولينك.": "Describe the app in detail: features, look, any accounts or tools. Zaki builds a full HTML file with a preview and a link.", "اوصف الملف المطلوب: النوع والمحتوى. ممكن JSON أو CSV أو كود أو تقرير Markdown.": "Describe the file you want: type and content. JSON, CSV, code or a Markdown report.", "بدون عنوان": "Untitled", "بوت": "Bot", "بوت ألعاب أسئلة وثقافة مع نقاط": "Quiz and trivia game bot with scores", "بوت حفظ ملاحظات ومهام بأوامر": "Notes and tasks bot with commands", "بوت رد تلقائي على العملاء بردود جاهزة": "Auto-reply bot for customers with canned answers", "بوت يرسل رسالة ترحيب لأي عضو جديد": "Bot that welcomes every new member", "تم التحديث ✨": "Updated ✨", "تمام، هنفكّرك في الميعاد ⏰": "Done, I will remind you on time ⏰", "حاسبة تقسيمة فاتورة الأكل بين الأصحاب": "Bill splitter for food with friends", "حدد ميعاد التذكير.": "Pick a reminder time.", "حسابك موقوف.": "Your account is suspended.", "حصلت مشكلة في الاتصال بالسيرفر.": "There was a connection problem with the server.", "حصلت مشكلة.": "Something went wrong.", "حصلت مشكلة، جرّب تاني.": "Something went wrong, try again.", "سبحة إلكترونية بتصميم أنيق وعدّاد وأذكار": "Elegant digital tasbih with counter and adhkar", "عمل": "action", "قائمة مهام يومية مع حفظ تلقائي": "Daily task list with autosave", "كمّل التفاصيل بعد البرومبت ✍️": "Add the details after the prompt ✍️", "مثال: بوت لإدارة حجز مواعيد عيادة، بيعرض الأوقات المتاحة ويأكد الحجز…": "e.g. A bot for clinic appointments that shows available slots and confirms the booking…", "مثال: تطبيق آلة حاسبة للراتب المصري بيحسب الضرايب والتأمينات ويعرض النتيجة برسم بسيط…": "e.g. An Egyptian salary calculator with taxes, insurance and a simple chart…", "مثال: ملف JSON فيه 20 سؤال ثقافة عامة مع الإجابات والاختيارات…": "e.g. A JSON file with 20 general-knowledge questions, answers and options…", "مسح التذكير": "Delete reminder", "مسح الحقيقة": "Delete fact", "مش قادر أحفظ التذكير.": "Could not save the reminder.", "مش قادر أحفظ الحقيقة.": "Could not save the fact.", "مش قادر أغيّر الوضع.": "Could not change the mode.", "مش قادر أمسح التذكير.": "Could not delete the reminder.", "مش قادر أمسح الحقيقة.": "Could not delete the fact.", "مش قادر أنسخ — اضغط مطولًا على اللينك.": "Could not copy — long-press the link.", "مش قادر أوصل للسيرفر دلوقتي. اقفل التطبيق وجرّب تاني.": "Cannot reach the server right now. Close the app and try again.", "ملف": "File", "ملف CSV بمصاريف شهرية نموذجية": "CSV of typical monthly expenses", "ملف HTML لصفحة هبوط لقهوة مختصة": "HTML landing page for a specialty coffee shop", "ملف JSON فيه 10 أسئلة ثقافية وإجاباتها": "JSON with 10 trivia questions and their answers", "ملف Markdown لخطة مذاكرة أسبوعية": "Markdown weekly study plan", "يا صديقي": "my friend", "👁️ معاينة": "👁️ Preview", "💬 اسأل ذكي": "💬 Ask Zaki", "📄 اطلب ملف جاهز": "📄 Request a ready-made file", "📱 اطلب ميني أب جديد": "📱 Request a new mini app", "🤖 اطلب بوت تيليجرام جديد": "🤖 Request a new Telegram bot", "&lt;b&gt;عريض&lt;/b&gt;": "&lt;b&gt;bold&lt;/b&gt;", ") جاهز للتدريب على أي مزوّد يدعم Fine-tuning. التقييمات السلبية 👎 بتبان هنا للمراجعة ومش بتدخل الملف.": ") is ready to train on any provider that supports fine-tuning. Negative ratings 👎 show here for review and are left out of the file.", "/ 3500 حرف": "/ 3500 chars", "أقسام اللوحة": "Panel sections", "إدارة المزوّدين ←": "Manage providers ←", "إدارة كاملة للبوت والمستخدمين والذكاء الاصطناعي": "Full control of the bot, users and AI", "إزاي أدرّب البوت؟": "How do I train the bot?", "ارفع الملف لأي مزوّد يدعم Fine-tuning (OpenAI / Together / Fireworks / Google…)": "Upload the file to any provider that supports fine-tuning (OpenAI / Together / Fireworks / Google…)", "اكتب نص الإذاعة هنا…": "Write the broadcast text here…", "البوت بيجرّب المزوّدين بالترتيب، ولو مزوّد فشل بيتوقف مؤقتًا وينقل تلقائيًا لغيره. «إعادة تفعيل» بتصفّر الأخطاء فورًا، و«تعطيل مؤقت» بتوقفه 15 دقيقة.": "The bot tries providers in order; a failing provider is paused and traffic moves to the next one. “Re-enable” clears its errors immediately, and “Pause” stops it for 15 minutes.", "التقييمات الإيجابية 👍 بتتحوّل لملف JSONL بصيغة OpenAI Chat (": "Positive ratings 👍 become a JSONL file in OpenAI chat format (", "الرسالة بتتبعت لكل المستخدمين غير المحظورين (حتى 5000 مستخدم) على تيليجرام. اكتبها بصيغة HTML لو محتاج:": "The message goes to every non-banned user (up to 5000) on Telegram. Write it as HTML if you need to:", "الكل": "All", "اللي في": "shown from", "بالاسم أو @يوزر أو رقم ID…": "by name, @username or ID…", "بحث": "Search", "تحميل المزيد": "Load more", "جاري فتح لوحة التحكم…": "Opening the control panel…", "حدّث": "Refresh", "خروج": "Log out", "خلّي المستخدمين يقيّموا الردود بـ 👍 أو 👎 تحت كل رد في البوت.": "Let users rate replies with 👍 or 👎 under every bot answer.", "دخول": "Log in", "ذكي v2 — لوحة الإدارة": "Zaki v2 — Admin panel", "ذكي — لوحة الأدمن": "Zaki — Admin panel", "رمز لوحة الأدمن": "Admin panel token", "للموديل المدرَّب في": "for the model trained in", "لو فتحت اللوحة من جوه تيليجرام بحساب أدمن هتدخل تلقائيًا.": "Opening the panel inside Telegram with an admin account signs you in automatically.", "لوحة تحكم ذكي": "Zaki control panel", "من المتصفح العادي، دخّل رمز": "From a normal browser, enter the", "من هنا.": "code from here.", "ميني أبس، بوتات، وملفات عملها المستخدمين — المعاينة بتشتغل في sandbox بـ CSP صارم.": "Mini apps, bots and files users made — previews run in a sandbox with a strict CSP.", "نزّل ملف": "Download the file", "وشغّل البوت.": "and run the bot.", "— وابعت بعد ما تتأكد من النص.": "— then send once you are sure of the text.", "⬇️ تنزيل finetune_dataset.jsonl": "⬇️ Download finetune_dataset.jsonl", "⭐ التقييمات": "⭐ Ratings", "⭐ تقييمات الردود": "⭐ Reply ratings", "🏆 أكتر الداعمين": "🏆 Top referrers", "👍 إيجابي": "👍 Positive", "👎 سلبي": "👎 Negative", "👥 المستخدمين": "👥 Users", "💸 تكلفة العمليات": "💸 Action costs", "📁 أحدث المشاريع": "📁 Latest projects", "📁 المشاريع": "📁 Projects", "📊 نظرة عامة": "📊 Overview", "📚 التدريب": "📚 Training", "📚 داتاسِت التدريب (Fine-tuning)": "📚 Training dataset (fine-tuning)", "📢 إذاعة": "📢 Broadcast", "📢 إرسال رسالة لكل المستخدمين": "📢 Send a message to every user", "📤 إرسال الإذاعة": "📤 Send broadcast", "🔍 البحث عن مستخدم": "🔍 Find a user", "🛠️ لوحة أدمن ذكي": "🛠️ Zaki admin panel", "🧩 المزوّدين": "🧩 Providers", "🧩 حالة المزوّدين": "🧩 Provider status", "🧩 مزوّدو الذكاء الاصطناعي": "🧩 AI providers", "(بحث: {q})": "(search: {q})", "{n} تقييم": "{n} ratings", "{n} رسالة": "{n} messages", "{n} مزوّد · {vision}": "{n} providers · {vision}", "{n} مشروع": "{n} projects", "± رسالة": "± messages", "· 👁️ بصري": "· 👁️ vision", "أهلًا بيك في لوحة التحكم 👋": "Welcome to the control panel 👋", "اتحظر الحساب 🚫": "Account banned 🚫", "اتعطّل المزوّد مؤقتًا ⏸️": "Provider paused ⏸️", "اتفعّل المزوّد تاني ♻️": "Provider re-enabled ♻️", "اتفك الحظر ✅": "Ban lifted ✅", "اكتب رصيد صحيح من 0 وأعلى.": "Enter a valid balance of 0 or more.", "اكتب رقم صحيح للتغيير.": "Enter a valid change amount.", "اكتب نص الرسالة الأول.": "Write the message text first.", "الجلسة انتهت أو الرمز مش صحيح. سجّل الدخول تاني.": "The session ended or the token is wrong. Sign in again.", "الرمز غلط. اتأكد من ADMIN_PANEL_TOKEN في .env.": "Wrong token. Check ADMIN_PANEL_TOKEN in .env.", "بدون اسم": "No name", "بدون بصري": "no vision", "بيتم عرض {n} من إجمالي {total} مستخدم": "Showing {n} of {total} users", "تحظر {u} ({id})؟ مش هيقدر يستخدم البوت.": "Ban {u} ({id})? They will not be able to use the bot.", "ترحيب {w} · دعوة +{r}": "Welcome {w} · invite +{r}", "تعطّل المزوّد «{name}» مؤقتًا لمدة 15 دقيقة؟": "Pause provider “{name}” for 15 minutes?", "تعيد تفعيل المزوّد «{name}» وتصفّر عدّاد فشله؟": "Re-enable provider “{name}” and reset its failure count?", "تعيين إلى": "Set to", "تعيين الرصيد": "Set balance", "تغيير الرصيد": "Change balance", "تفك الحظر عن {u}؟": "Lift the ban on {u}?", "تم تحديث رصيد {u} → {c} رسالة ✅": "Balance updated for {u} → {c} messages ✅", "تم تنزيل الملف 📚": "File downloaded 📚", "حصلت مشكلة في الطلب.": "The request failed.", "خلصت الإذاعة 📢": "Broadcast finished 📢", "رد البوت": "Bot reply", "سؤال المستخدم": "User question", "غير مصرح.": "Not authorised.", "لسه مفيش إحالات ناجحة.": "No successful referrals yet.", "لسه مفيش مشاريع.": "No projects yet.", "مش قادر أجهّز الملف.": "Could not prepare the file.", "مش قادر أدخل دلوقتي.": "Cannot sign in right now.", "مش قادر أوصل للسيرفر: {msg}": "Cannot reach the server: {msg}", "مفيش تقييمات في الفلتر ده لسه.": "No ratings in this filter yet.", "مفيش مزوّدين متسجلين.": "No providers registered.", "مفيش نتائج.": "No results.", "هتبعت الرسالة دي لكل المستخدمين ({n} مستخدم). متأكد إن النص نهائي وهتبعتها؟": "This message goes to every user ({n} users). Sure the text is final and you want to send it?", "— فشل {f} (ممكن يكونوا حاظرين البوت).": " — {f} failed (they may have blocked the bot).", "⏳ إحالة معلّقة": "⏳ Pending referral", "⏸️ تعطيل مؤقت (15 د)": "⏸️ Pause (15 min)", "♻️ إعادة تفعيل": "♻️ Re-enable", "⚠️ آخر خطأ: {e}": "⚠️ Last error: {e}", "✅ اترسلت لـ {sent} من {total} مستخدم": "✅ Sent to {sent} of {total} users", "✅ فك الحظر": "✅ Lift ban", "✅ نجاح {n}": "✅ {n} ok", "✨ جداد النهارده": "✨ New today", "❌ فشل {n}": "❌ {n} failed", "➕ تطبيق": "➕ App", "🎁 إحالات {n}": "🎁 {n} referrals", "🎁 إحالات ناجحة": "🎁 Successful referrals", "🎁 إحالة محسوبة": "🎁 Counted referral", "🎯 تعيين": "🎯 Set", "👁️ بصري متاح": "👁️ vision available", "👁️ قراءة الصور متاحة": "👁️ Image reading available", "👁️ قراءة الصور مش مفعّلة": "👁️ Image reading is off", "👋 ترحيب / دعوة": "👋 Welcome / invite", "👍 تقييم إيجابي": "👍 Positive rating", "👎 تقييم سلبي": "👎 Negative rating", "👤 دعاه {n}": "👤 Invited by {n}", "💬 رسائل": "💬 Messages", "💸 رصيد مستهلك": "💸 Credits spent", "📉 مستهلك {n}": "📉 {n} spent", "📚 أمثلة تدريب": "📚 Training examples", "🔋 رصيد متبقي": "🔋 Credits left", "🕒 متوقف {s}ث": "🕒 Paused {s}s", "🚫 حسابات موقوفة": "🚫 Banned accounts", "🚫 حظر": "🚫 Ban", "🚫 موقوف": "🚫 Banned", "🛠️ مشاريع": "🛠️ Projects", "🟡 متوقف {s}ث": "🟡 Paused {s}s", "🟢 شغال": "🟢 Working", "🟢 نشطين النهارده": "🟢 Active today", "🧠 حقائق محفوظة": "🧠 Saved facts", "عام": "General", "مبرمج": "Developer", "مدرّس": "Teacher", "مترجم": "Translator", "كاتب": "Writer", "مختصر": "Brief", "مساعد متوازن: شرح واضح وإجابات مباشرة.": "A balanced assistant: clear explanations and direct answers.", "كود كامل شغّال، مع سبب كل قرار تقني.": "Complete working code, with the reason behind each technical choice.", "شرح خطوة بخطوة بمثال، وبسّط أي مصطلح.": "Step-by-step explanation with an example, and every term simplified.", "ترجمة دقيقة عربي ↔ إنجليزي بنفس النبرة.": "Accurate Arabic ↔ English translation in the same tone.", "نصوص عربية مصقولة جاهزة للنشر.": "Polished Arabic copy ready to publish.", "أقصر إجابة مفيدة، نقاط فقط.": "The shortest useful answer, bullets only.", "لخّص نص": "Summarise text", "اكتب إيميل": "Write an email", "راجع كود": "Review code", "اشرح ببساطة": "Explain simply", "خطة عمل": "Action plan", "ترجم للعربي": "Translate to Arabic", "حسّن السيرة": "Improve my CV", "بوست سوشيال": "Social post", "صلّح رسالة خطأ": "Fix an error message", "أفكار": "Ideas", "قارن بين حاجتين": "Compare two things", "💬 محادثة / سؤال": "💬 Chat / question", "🖼️ قراءة صورة": "🖼️ Read an image", "📄 قراءة ملف / APK / PDF": "📄 Read a file / APK / PDF", "📱 بناء ميني أب": "📱 Build a mini app", "🤖 بناء بوت": "🤖 Build a bot", "الوضع بقى: {mode}": "Mode is now: {mode}", "معاينة": "Preview", "ابعت /start الأول.": "Send /start first.", "اختار اللغة:": "Choose the language:", "اختار لغة البوت:": "Choose the bot language:", "اللغة الحالية: {lang}": "Current language: {lang}", "تم تغيير اللغة ✅": "Language changed ✅" };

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

  function tf(text, vars) {
    var out = t(text);
    if (vars) {
      Object.keys(vars).forEach(function (key) {
        out = out.split("{" + key + "}").join(String(vars[key]));
      });
    }
    return out;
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
    tf: tf,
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
