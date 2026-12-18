# بوت «ذكي» — مساعد ذكاء اصطناعي متكامل على تيليجرام (v2.1)

بوت تيليجرام بيشتغل على **أي مزوّد متوافق مع OpenAI Chat Completions**، ومعاه تبديل
تلقائي بين المزوّدين (failover) لما واحد يقع أو يوصل حده. البوت شغّال **من غير أي
مفتاح** على الكتالوج المجاني المدمج، وبيزوّد مزوّدين أقوى تلقائيًا أول ما مفتاحهم
يبقى موجود في متغيرات البيئة.

## الأوامر والميزات

| الأمر / الميزة | بيعمل إيه |
|---|---|
| أي رسالة / `/ask سؤال` | محادثة ذكية بذاكرة لآخر الرسايل + حقائق عن المستخدم |
| 🖼️ صورة (أو صورة كملف) | قراءة الصورة وتحليلها (OCR / شرح / استخراج) عبر مزوّد بصري |
| 📎 ملف (PDF · TXT/MD/JSON/CSV/كود · ZIP · APK) | قراءة الملف وتحليله — APK وZIP تحليل ثابت من الفهرس بدون تشغيل |
| `/app وصف` | يبني ميني أب HTML كامل + ملف + لينك معاينة + زر فتح جوه تيليجرام |
| `/bot وصف` | يبني بوت تيليجرام كامل (`bot.py` + `requirements.txt`) |
| `/file وصف` | يبني أي ملف (JSON، Markdown، CSV، كود…) ويرجعه للتحميل |
| `/projects` | آخر أعمال المستخدم |
| `/remember نص` · `/facts` · `/forget رقم` · `/clear` | ذاكرة طويلة المدى + مسح ذاكرة المحادثة |
| `/credits` · `/invite` | رصيد النقاط · لينك الدعوة وعدّاد الإحالات |
| `/mini` | فتح التطبيق المصغّر (مركز التحكم) |
| 👍 / 👎 تحت أي رد | تقييم → يتخزن كبيانات تدريب جاهزة |
| `/help` · `/id` · `/admin` | المساعدة · رقم المستخدم · لوحة الأدمن |

## المزوّدين: إزاي بيشتغل الترتيب

1. **الإعداد الصريح** (`providers.json`) لو موجود — أعلى أولوية.
2. **متغيرات `AI_*`** القديمة لو موجودة.
3. **الكتالوج المدمج** (`bot/catalog.py`): بيتبني منه كل مزوّد متاح دلوقتي، بترتيب
   `priority`، والأقل رقم بيتجرب الأول.

كل مزوّد بيفشل بيتحط في cooldown بمدة حسب نوع الخطأ:

| الخطأ | المدة |
|---|---|
| 401 / 403 (مفتاح) | ٣٠ دقيقة |
| 402 (كوتا) | ساعة |
| 429 (حد) | حسب `Retry-After` أو دقيقتين |
| 404 (موديل/مسار) | ٣٠ دقيقة |
| 400 | ٥ دقايق |
| 5xx | دقيقة |
| timeout / شبكة | ٣٠ ثانية |

البوت بيكمّل على المزوّد اللي بعده في **نفس الطلب**، والمستخدم مش بيشوف خطأ إلا لو
كل المزوّدين فشلوا.

### مزوّدين بدون مفتاح (شغالين من أول تشغيل)

Kilo · BlockRun · BeaverNet · JarvisClaw · FLM · Pollinations · GrexLabs ·
OVHcloud · AI Horde — وكلهم اتفحصوا بطلب حقيقي.

### مزوّدين بمفتاح (بيتفعّلوا لو المفتاح موجود)

OpenRouter · Google Gemini · Cloudflare Workers AI · Numes · LLM.kiwi · Hanzo · Synap402

المفاتيح **بتتقرأ من متغيرات البيئة بس** (`api_key_env` في الكتالوج، أو `${VAR}`).
مفيش مفتاح بيتكتب في الكود ولا في `providers.json`.

```bash
export OPENROUTER_API_KEY=...      # OpenRouter
export GEMINI_API_KEY=...          # Google AI Studio
export CLOUDFLARE_API_TOKEN=...    # Cloudflare Workers AI
export CLOUDFLARE_ACCOUNT_ID=...   # + الـaccount id
```

## التشغيل

```bash
cp .env.example .env      # املأ BOT_TOKEN على الأقل
pip install -r requirements.txt

python -m bot.main            # webhook لو PUBLIC_URL موجود، وإلا polling
MODE=polling python -m bot.main   # تشغيل محلي من غير دومين
```

فحص المزوّدين قبل النشر (مش محتاج توكن تيليجرام):

```bash
python scripts/check_providers.py          # كل مزوّد لوحده
python scripts/check_providers.py --chain  # سلسلة الـfallback كاملة
```

### متغيرات البيئة المهمة

| المتغير | معناه |
|---|---|
| `BOT_TOKEN` | توكن البوت من BotFather (سر) |
| `PUBLIC_URL` | دومين https بتاع الخدمة (مطلوب في webhook) |
| `MODE` | `webhook` أو `polling` (افتراضي: webhook لو فيه PUBLIC_URL) |
| `ADMIN_IDS` | أرقام تيليجرام للأدمنية، مفصولة بفاصلة |
| `PROVIDERS_DISABLED` | مزوّدين تتعطل بالاسم |
| `PROVIDERS_ONLY` | اشتغل على مزوّدين معيّنين بس |
| `KEEPALIVE_MINUTES` | البوت يبعت لنفسه ping كل كام دقيقة (للاستضافة المجانية) |

## النشر على Render (مجاني، من غير كارت)

الريبو فيه `Dockerfile` و`render.yaml` جاهزين.

1. New → Web Service → **Public Git repository** → حط لينك الريبو.
2. Runtime: **Docker**، Plan: **Free**.
3. Environment:
   - `BOT_TOKEN` (Secret)
   - `PUBLIC_URL` = `https://<اسم-الخدمة>.onrender.com`
   - `ADMIN_IDS`
   - `MODE=webhook`، `KEEPALIVE_MINUTES=10`
4. أول نشر بياخد ٢-٤ دقايق. بعدها الويبهوك بيتسجل تلقائيًا وقت التشغيل.

**حدود الخطة المجانية:** الخدمة بتنام بعد ١٥ دقيقة من غير زيارات، وبتقوم في خلال
دقيقة تقريبًا لما يجيها طلب. الـself-ping (`KEEPALIVE_MINUTES`) بيمنع النوم. ونظام
الملفات مؤقت: أي restart بيرجّع قاعدة البيانات لأول حالة — للنقاط والذاكرة الدائمة
على المدى الطويل محتاج Postgres (Render Postgres مجاني ٣٠ يوم، أو Neon مجاني).

## الاختبارات

```bash
python -m tests.test_core      # ١٢٣ اختبار وحدة
python -m tests.test_web       # اختبارات الويب والتكامل
python -m tests.test_builders
python -m tests.smoke_test
```

## هيكل المشروع

```
bot/
  main.py        نقطة التشغيل (webhook + polling)
  config.py      قراءة الإعدادات من البيئة
  catalog.py     كتالوج المزوّدين المجانيين
  providers.py   تحميل المزوّدين + قراءة المفاتيح من البيئة
  ai.py          مجموعة المزوّدين + الـfailover
  handlers.py    أوامر ورسايل تيليجرام
  db.py          SQLite (مستخدمين، نقاط، ذاكرة، مشاريع)
  web_routes.py  /healthz · التطبيق المصغّر · لوحة الأدمن
scripts/
  check_providers.py   فحص المزوّدين
  export_dataset.py    تصدير بيانات التقييم
deploy/            ملفات systemd وCaddy (لو حبيت تشغله على VPS)
```
