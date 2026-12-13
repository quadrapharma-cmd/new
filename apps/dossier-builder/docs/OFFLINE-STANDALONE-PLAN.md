# eBOX من غير نت، ومن غير Claude، وكبرنامج مستقل — المنطق والخطة (مسودة للموافقة، 13/12/2026)

> طلبك (12/12): «هل ممكن ان لو النت فاصل البرنامج يشتغل و يجهز لحد ما النت يرجع انت تتدخل و تشتغل او الليمت الأسبوعي خلص
> اشغل و تعمل كل شغلك و تنظر كلود يرجع تكمل؟ و هل نفس الكود ده ينفع برنامج ستاند ألون ينزل علي جهاز بس يفضل بكل المنطق و
> الكود اللي عملناه» — ثم: «اعمل خطة محكمة و ذكية للطلبات ديه و منطق و فكر فيها كويس لحد ما اقولك أبدا هنركز حاليا علي
> البرنامج السحابي».
>
> **الحالة:** منطق وخطة بس. مفيش ولا سطر كود من الخطة دي هيتكتب قبل ما تقول «ابدأ». الشغل الحالي كله على البرنامج السحابي.

## 1. الإجابة في خمس سطور

1. **نفس الكود ينفع برنامج مستقل: أيوه**، ومن غير إعادة كتابة. الصفحة والبرنامج والمحرك متفصّلين عن claude.ai أصلًا؛ الناقص قطعتين صغيرتين (مخزن محلي + «ساعي» محلي) وتجهيز التثبيت.
2. **من غير نت:** البرنامج المستقل يعمل الخطوات 1–6 و9 و10 لوحده على جهازك. شغل Claude (الخطوة 7 وكتابة الناقص في 8) يتحط في طابور، ويكمل أول ما النت يرجع.
3. **الليمت الأسبوعي خلص:** في السحابة مفيش خطوة تتحرك من غير دور لـ Claude — ده قيد من المنصة مش من كودنا. اللي نقدر عليه في السحابة: مفيش طلب يضيع، والشغل يكمل لوحده أول ما Claude يرجع، ونقلل عدد المرات اللي بنحتاجه فيها. الحل الكامل للحالة دي هو البرنامج على الجهاز.
4. **شغل Claude نفسه مالوش بديل:** يا يستنى (ببلاش)، يا يشتغل بمفتاح Claude مدفوع (مستقل عن الليمت الأسبوعي). من غير نت مفيش Claude بأي طريق.
5. **كود واحد دايمًا:** مش هعمل نسخة تانية من البرنامج. نفس الصفحة ونفس البرنامج ونفس القواعد في السحابة وعلى الجهاز، ونفس الاختبارات على الاتنين.

## 2. المنطق: مين بيعمل إيه النهارده

| الدور | مين | محتاج نت؟ | محتاج Claude؟ |
|---|---|---|---|
| **الوش** — الصفحة اللي بتشتغل عليها | صفحة على claude.ai | أيوه | لا |
| **الإيدين** — البرنامج اللي بيقرا ويقسّم ويجمّع ويفحص ويبني الملف الإلكتروني والتقرير (الخطوات 1–6 و9 و10) | كود بايثون وأدوات على جهاز السحابة | لا | لا |
| **المخ** — قرارات الخطوة 7، كتابة الناقص في 8، قراءة ورقة لملء الورقتين، الرد على ملاحظات المراجعة | Claude | أيوه | أيوه |
| **الساعي** — اللي بياخد طلبك من الصفحة، يشغّل البرنامج، ويرجّع النتيجة للصفحة | **Claude برضه** | أيوه | أيوه |

**العقدة كلها في السطر الأخير.** النهارده الإيدين مبتتحركش إلا لما المخ يشيل الطلب بنفسه. عشان كده لما الليمت يخلص كل حاجة بتقف، مع إن 8 خطوات من 10 مفيهاش أي تفكير.

**فكرة الخطة:** نفصل الساعي عن المخ. الإيدين يبقى ليها ساعي من غير Claude، وشغل المخ يبقى طابور بيستنى ويكمل من حيث وقف.

## 3. اللي اتأكدت منه في الكود (حقائق، مش تخمين)

1. الصفحة بتكلم claude.ai من **باب واحد** (`window.claude.use`, `steps/index.html:5509`) لست خدمات: المخزن، الملفات المرفوعة، الرسائل لـ Claude، Google Drive، سؤال Claude من الصفحة، التنزيل.
2. اختبارات الصفحة (168 اختبار) بتشغّل الصفحة كلها على **بديل محلي** للخدمات الست، حوالي 75 سطر (`tests/test_steps_page.py`, `STAND_IN`). يعني الصفحة مربوطة بشكل الباب، مش بـ claude.ai نفسه.
3. برنامج الخطوات (`steps/driver.py`) «لا يصل إلى الشبكة ولا إلى الصفحة» — ده كلامه هو في أول الملف. شغله كله على مجلد، وبيقول بنفسه إيه المطلوب بعد كده (`next`) بصيغة يقراها برنامج، وعارف إن 7 و8 بس فيهم شغل Claude (`CLAUDE_PART = (7, 8)`).
4. المحرك (`engine/dossier_engine/combined`) بايثون وأدوات (التعرف الضوئي، LibreOffice، أدوات PDF). الخطوات 1–6 و9 و10 مش محتاجة نت.
5. قرارات الخطوة 7 ليها **طريقين جاهزين**: الجلسة باشتراكك (المستعمل النهارده)، ومفتاح Claude مدفوع (`decide/run.py`: بيكمل من حيث وقف، وبسقف صرف 25 دولار للملف افتراضيًا). كتابة الخطوة 8 ليها طريق الجلسة بس — طريق المفتاح لسه يتبني.
6. مخزن الصفحة مالوش غير بابين: الصفحة نفسها (في متصفحك) وأدوات Claude. برنامج عادي على جهاز السحابة ميقدرش يقراه ولا يكتب فيه. ومش هبني على أي باب غير موثّق.
7. فيه **نسخة Mac اتبنت واتختبرت يوم 22/11** على أجهزة GitHub (`mac/`): فيها المحرك كله، و Claude بمفتاح، وأدوات حوالي 3 جيجا، وبتكمل من حيث وقفت. لكن بواجهتها القديمة، مش صفحة العشر خطوات. و Windows متبناش للمحرك الجديد.
8. طلبك يوم 8/12 على ملف اللقاح **اتحفظ في الصفحة وفضل 4 أيام من غير ما يتخدم**: جه والجلسة مشغولة، واتأجّل واتنسى. من يومها فيه قاعدة مكتوبة (أراجع الطلبات المفتوحة قبل ما أقفل أي دور)، لكنها معتمدة على انضباط الجلسة مش على كود، ومفيش منبّه دوري. الثغرة دي لسه موجودة في السحابة.
9. استرجاع ملف على جهاز فاضي شغّال ومجرّب (`keep` / `restore`): نفس الملفات تتقري تاني، وقراراتك وقرارات Claude ترجع، وكل خطوة تتعمل بترتيبها. ده اللي هنبني عليه نقل الملف بين السحابة والجهاز.
10. الصفحة بتحمّل عارض الـPDF والخطوط من النت. في النسخة المستقلة لازم يبقوا جوه البرنامج (الاختبارات بتعمل كده فعلًا).
11. في برنامج الخطوات نداءات خاصة بـ Linux (`/proc` وإشارات الإيقاف). محتاجة بديل على Windows.
12. **جديد في claude.ai:** الصفحة ممكن «تتثبّت كبرنامج» من تطبيق Claude للكمبيوتر (Windows و Mac) وتاخد إذن تقرا ملفات الجهاز وتشغّل برامج عليه. **مقدرش أختبره من هنا.**
13. الجلسة دي تقدر — بموافقتك — تتوصّل بمجلد على جهازك وتشتغل عليه: المخ Claude باشتراكك، والإيدين جهازك. برضه مقدرش أختبره من غير جهازك.

## 4. القيود اللي مش هتتغير (بصراحة)

- **السحابة من غير Claude = مفيش تنفيذ.** أقصى حاجة: الطلب ميضيعش، ويتنفذ لوحده أول ما Claude يرجع.
- **من غير نت مفيش Claude**، لا باشتراك ولا بمفتاح.
- **اشتراك claude.ai مينفعش يتسجّل بيه جوه برنامج خارجي** (اتفقنا عليها 14/11). لعملاء غيرك: مفتاح مدفوع، أو موافقة من Anthropic.
- **اللي مقدرش أختبره من هنا:** التثبيت على جهازك أنت، و Claude وهو بيرد جوه claude.ai بحسابك. أي حاجة من دي هتتقال لك قبل ما أبدأ فيها، ومش هتتسلّم كـ«مجرّبة» غير بعد تجربتها معاك.
- **الأدوات تقيلة:** حوالي 3 جيجا على الجهاز، ومساحة حوالي 4 أضعاف حجم الملف.

## 5. التصميم: كود واحد، وثلاث أغلفة

| | **السحابة** (النهارده) | **الجهاز** (المستقل) | **خدمة مستضافة** (بعدين، لو البرنامج اتباع) |
|---|---|---|---|
| الصفحة | على claude.ai | نفس الملف، يفتحه البرنامج على جهازك | نفس الملف |
| المخزن | مخزن الصفحة | مجلد على جهازك | سيرفر |
| الإيدين | جهاز السحابة | جهازك | سيرفر |
| الساعي | Claude | برنامج صغير من غير Claude | برنامج صغير |
| المخ | Claude باشتراكك | يستنى / Claude باشتراكك على جهازك / مفتاح | مفتاح |
| من غير نت | لا | **أيوه** للخطوات الآلية | لا |
| الليمت خلص | يستنى ويكمل لوحده | الخطوات الآلية تشتغل؛ شغل Claude يستنى أو بالمفتاح | بالمفتاح |

**أربع قواعد تحافظ على «كود واحد»:**

1. ملف صفحة واحد. فرق الأغلفة كله ورا الباب الواحد، زائد سطر وصف للغلاف تقراه الصفحة (مثال: على الجهاز «اختر مجلدًا من هذا الجهاز» بدل رابط Drive).
2. برنامج خطوات واحد، محرك واحد، قواعد واحدة. الساعي مفيهوش أي منطق ملفات: يسأل `next` وينفّذ اللي يتقال له.
3. مجموعة اختبارات واحدة تتشغّل على كل غلاف.
4. واجبات Claude تفضل في مكان واحد (`steps/STEPS.md`). واجبات الساعي تتحوّل من كلام لكود، والسحابة تستعمل نفس الكود — يعني السحابة نفسها تبقى أثبت وأرخص في الليمت.

**الطابور — مفهوم واحد في كل الأغلفة:** كل شغلة ليها صاحب: البرنامج، أو Claude، أو أنت. وليها حالة ظاهرة في الصفحة: «يعمل الآن»، «تنتظرك»، و(جديد) **«ينتظر Claude»** مع السبب (النت فاصل / الحدّ انتهى / لا مفتاح). الطلب معروف برقمه، فمستحيل يتنفّذ مرتين. وكل شغلة اتقطعت تكمل من حيث وقفت.

## 6. الخطة على مراحل — كل مرحلة تنفع لوحدها حتى لو اللي بعدها ماتعملش

الحجم بـ«جلسة شغل طويلة» زي جلسة النهارده. **تقدير مبدئي، مش وعد.**

### المرحلة 0 — السحابة: مفيش طلب يضيع، والشغل يكمل لوحده (الوحيدة اللي في البرنامج السحابي نفسه)

| | |
|---|---|
| **هتاخد إيه** | أي طلب اتحفظ في الصفحة يتخدم أول ما Claude يصحى، بالترتيب، مرة واحدة. والصفحة تقول لك الحقيقة وهي مستنية بدل «أُرسل الطلب» وسكوت. |
| **0.1 لمّ اللي فات** | عند كل صحيان، بكود مش بالذاكرة: كل الطلبات اللي محدش خدمها في كل الملفات (خطوات، قراءة روابط، ملاحظات مراجعة، ملفات للناقص) تتخدم الأقدم فالأقدم. بتقفل ثغرة 8/12 من أصلها. |
| **0.2 الصفحة تقول الحقيقة** | طلب اتبعت ومبدأش خلال دقائق: «طلبك محفوظ ولم يبدأ تنفيذه: قد يكون Claude غير متاح الآن. لا يلزمك شيء: يُنفَّذ عند عودته، ولا تُعد الضغط.» |
| **0.3 منبّه دوري** (اختياري — قرار 4) | كل كام ساعة الجلسة تصحى وتشوف فيه طلب مستني ولا لأ. أول صحيان بعد رجوع الليمت يخدم اللي اتراكم. تكلفته: دور صغير كل مرة حتى لو مفيش حاجة. |
| **0.4 تنفيذ متواصل** (اختياري — قرار 3) | زرار «نفّذ الخطوات الآلية حتى القرار» (1←6) وزرار «أكمل حتى التقرير» (8←10): ضغطة واحدة، والجهاز يكمل في الخلفية ساعة من غير ما يحتاج Claude غير دقيقة في الأول ودقيقة في الآخر. الافتراضي يفضل زي ما طلبت 3/12: تبويب بتبويب. |
| **0.5 جلسة خدمة خفيفة** (اختياري) | جلسة منفصلة لخدمة الصفحة غير جلسة التطوير: كل صحيان أرخص في الليمت (تقديري: عدة أضعاف)، ومفيش طلب يستنى ورا اختبار طويل. تمنها: كل ملف مفتوح يترجّع مرة على جهازها (حوالي ساعة). |
| **الاختبار** | مخزن مصنوع فيه 3 طلبات اتحفظوا «والجلسة غايبة» ← صحيان واحد يخدم التلاتة بالترتيب، كل واحد مرة. ثم اختبارات الصفحة، ثم فحص مخزنك الحقيقي، ثم المجموعة كلها. كله من هنا. |
| **الحجم** | جلسة واحدة (0.1 و0.2). كل اختياري نص جلسة. |

### المرحلة 1 — الملف المحمول `.ebox` (هو نفسه «النسخة الاحتياطية» اللي كنت طلبتها)

| | |
|---|---|
| **هتاخد إيه** | ملف واحد لكل ملف تسجيل: الورقتين، طلباتك وإجاباتك، سجلات الخطوات، قرارات Claude، ملاحظاتك وعلامات «راجعتُه»، وقائمة ملفاتك ببصمتها. تنزّله وترفعه. |
| **ليه هو المفتاح** | صيغة واحدة لتلات حاجات: نسخة احتياطية، نقل ملف من السحابة للجهاز والعكس، وإنك تبعت لي حالة ملف لو فيه مشكلة. |
| **قاعدة الأمان** | الملف له **بيت واحد** في أي وقت. «انقله» بيقفل الأصل (يتقري بس) عشان ميبقاش فيه نسختين بيتغيّروا. «نسخة احتياطية» بتسيب الأصل شغّال. |
| **على إيه مبني** | `keep` / `restore` الموجودين والمجرّبين على ملفين حقيقيين. |
| **الاختبار** | تصدير ← محو ← استيراد ← استرجاع ← كل سجل يطلع مطابق حرف بحرف، على ملف مصنوع ثم على ملفّيك الحقيقيين (في مساحة العمل بس، مفيش حاجة منهم تتنشر). كله من هنا. |
| **الحجم** | جلسة إلى جلستين. |

### المرحلة 2 — البرنامج على الجهاز، من غير نت (القلب، من غير تثبيت لسه)

| | |
|---|---|
| **هتاخد إيه** | نفس الصفحة بتفتح من البرنامج على الجهاز، والخطوات 1–6 و9 و10 بتشتغل من غير نت ومن غير Claude. الخطوة 7 بتقف على «ينتظر Claude». |
| **قطعتين جداد بس** | (أ) مخزن محلي ورا نفس الباب: مجلد على الجهاز بدل مخزن claude.ai، من غير حدّ 20 ميجا للملف. (ب) الساعي المحلي: يقرا الطلب، يسأل `next`، يشغّل الخطوة، يكتب السجل. |
| **اللي يتغيّر في الصفحة** | حالة «ينتظر Claude»، و«اختر مجلدًا من هذا الجهاز» بدل رابط Drive على الجهاز، و«افتح المجلد» بدل التنزيل. الباقي زي ما هو. |
| **الاختبار** | نفس اختبارات الصفحة الـ168 تتشغّل على المخزن المحلي الحقيقي بدل البديل. ملف مصنوع يمشي 1←6 **والشبكة مقطوعة فعلًا** (الاختبار يثبت إن مفيش اتصال طلع)، يقف عند 7، وبعد قرارات مصنوعة يكمل 8←10. قتل البرنامج وسط التعرف الضوئي ← يكمل من حيث وقف. كله من هنا على Linux. |
| **نقطة قرار بعدها** | أقيس السرعة والحجم على ملف حقيقي كبير، وأقول لك الأرقام قبل ما نكمل. |
| **الحجم** | 2–3 جلسات. |

### المرحلة 3 — Claude على الجهاز

| | |
|---|---|
| **3أ — باشتراكك** | نفس كتاب التشغيل (`STEPS.md`) على مجلد الجهاز: Claude Code على جهازك، أو الجلسة دي متوصّلة بمجلدك. من غير مفتاح ومن غير رفع ملفات. بيستنى لو الليمت خلص. **الاختبار:** من هنا على مخزن محلي في نفس الجهاز السحابي؛ وعلى جهازك أنت ← معاك. جلسة واحدة. |
| **3ب — بمفتاح مدفوع** | الخطوة 7 جاهزة. يتبني: كتابة الخطوة 8 والرد على ملاحظات المراجعة بنفس الطريقة، بسقف صرف لكل ملف، وتكمل من حيث وقفت عند انقطاع النت أو انتهاء السقف. **الاختبار:** اختبارات ببديل، ثم **تشغيل حي واحد بمفتاح حقيقي** على ملف مصنوع (تحطه أنت في إعدادات البيئة، مش في المحادثة، وأقول لك التكلفة قبل التشغيل). قبل التشغيل الحي مش هسمّيها «مجرّبة». جلستين. |
| **3ج — «النت رجع»** | بالمفتاح: الساعي يجرّب لوحده كل شوية ويكمل الطابور. بالاشتراك: المنبّه الدوري، أو كلمة «كمل» منك. |

### المرحلة 4 — التثبيت على الجهاز

| | |
|---|---|
| **Mac** | على تجهيز 22/11 الموجود (`mac/` وورشة GitHub): نبدّل الواجهة القديمة بصفحة العشر خطوات والساعي. 1–2 جلسة. |
| **Windows** | تجهيز جديد للأدوات على أجهزة Windows بتاعة GitHub (نفس إصدارات السحابة)، وبدائل نداءات Linux، ومسارات قصيرة (شجرة CTD عميقة وحدّ Windows 260 حرف). 2–4 جلسات. |
| **الاختبار** | كل بناء يشغّل على جهاز نضيف في GitHub: ملف مصنوع 1←6 و9←10 من غير نت، وقراءة صفحة عربي ممسوحة، ومسار طويل. ده دليل إنه بيتثبّت ويشتغل على جهاز نضيف. **جهازك أنت = القبول النهائي، وده بإيدك.** |
| **تحذير التثبيت** | من غير شهادات توقيع الجهاز هيحذّر أول مرة («افتح على أي حال»). الشهادات بفلوس سنوية (Apple حوالي 99 دولار؛ Windows أغلى) — قرار وقت ما يبقى فيه عملاء. |
| **محتاج منك** | موافقتك على بناء Windows/Mac (قاعدة 9) ونوع جهازك (قرار 1). |

### بعدين — لو البرنامج هيتباع

ترخيص وتفعيل، شهادات التوقيع، تحديث تلقائي، خدمة مستضافة بدل التثبيت، فصل بيانات كل عميل، دعم. مش في الخطة دي؛ بس التصميم سايب لها مكان.

### الترتيب وليه

`0 ← 1 ← 2 ← 3أ ← 4 (جهازك بس) ← 3ب`

- **0 الأول:** في البرنامج السحابي اللي بنركّز عليه، بتقفل ثغرة حصلت فعلًا، وأرخص حاجة.
- **1 قبل 2:** من غير الملف المحمول الجهاز والسحابة يبقوا جزيرتين. وهي أصلًا طلب قديم ليك.
- **3أ قبل 4:** مبتحتاجش بناء تقريبًا، فأول نسخة على جهازك تطلع كاملة (الخطوات الآلية + Claude باشتراكك).
- **3ب في الآخر:** محتاج فلوس مفتاح وتشغيل حي، ولازم للعملاء أكتر منك.

المجموع التقريبي: 10–15 جلسة طويلة. **ملاحظة مهمة:** الجلسات دي نفسها بتصرف من الليمت الأسبوعي. الأحسن تتعمل مرحلة مرحلة بين الملفات.

## 7. شغل Claude على الجهاز: تلات طرق

| الطريق | التكلفة | بيستنى؟ | ينفع لعملاء؟ | جاهز؟ |
|---|---|---|---|---|
| **يستنى** — البرنامج يخلّص شغله ويركن شغل Claude في الطابور | ببلاش | أيوه | أيوه | يتبني في المرحلة 2 |
| **باشتراكك** — Claude Code على جهازك أو الجلسة دي متوصّلة بمجلدك | من الليمت الأسبوعي | لو الليمت خلص | لا (لازم العميل يبقى عنده اشتراكه، ويتأكّد من شروط Anthropic قبل البيع) | كتاب التشغيل موجود |
| **بمفتاح مدفوع** | فلوس على قدّ الاستعمال، بسقف لكل ملف (25 دولار افتراضيًا). التكلفة الحقيقية تتقاس في أول تشغيل | لا (غير لو النت فاصل) | أيوه — ده الطريق النضيف للبيع | الخطوة 7 جاهزة؛ 8 والمراجعة يتبنوا |

**معلومة تفيد قرارك:** الليمت الأسبوعي بيتصرف على حاجتين: بناء البرنامج (الجلسات الطويلة دي) وتشغيل الملفات. المفتاح المدفوع بيفصل تشغيل الملفات عن الليمت خالص.

## 8. طريق مختصر محتمل (تجربة، مش وعد): تثبيت نفس الصفحة من تطبيق Claude للكمبيوتر

- **الفكرة:** نفس الصفحة المنشورة تتثبّت كبرنامج من تطبيق Claude على جهازك، وتشغّل المحرك على جهازك هي نفسها. المخزن يفضل على claude.ai، فملفاتك كلها قدامك زي ما هي.
- **تكسب إيه:** الخطوات الآلية تشتغل على جهازك من غير أي صرف من الليمت، ومن غير رفع ملفات، ومن غير ما نبني برنامج تثبيت.
- **عيوبه:** محتاج نت (الصفحة والمخزن على claude.ai) فمبيحلّش «النت فاصل». محتاج تطبيق Claude للكمبيوتر والميزة تكون مفتوحة على حسابك. مينفعش لعملاء برّه حسابك. و**مقدرش أختبره من هنا خالص** — يتجرّب معاك أنت بس.
- **رأيي:** مش الطريق الأساسي. بعد المرحلة 2 يبقى تجربة رخيصة، لأن الساعي المحلي هو نفسه اللي الصفحة المثبّتة هتشغّله.

## 9. المخاطر وإزاي هتتقفل

| الخطر | القفل |
|---|---|
| نسختين من نفس الملف بيتغيّروا (سحابة وجهاز) | قاعدة «بيت واحد»: «انقله» بيقفل الأصل. مفيش دمج خالص. |
| برنامج اتحدّث بين تصدير واستيراد، فأرقام الصفحات تختلف | كل خطوة مسجّل معاها نسخة البرنامج؛ الاستيراد يقول `program_changed` ويعيد من الخطوة المتأثرة (موجود في `restore`). |
| Windows: أداة ناقصة، خط عربي، LibreOffice أبطأ، مسارات أطول من 260 حرف | نفس إصدارات السحابة، اختبار عربي ومسار طويل جوه كل بناء، ومجلد شغل قصير. |
| جهازك أبطأ من السحابة | قياس على ملف حقيقي كبير بعد المرحلة 2، والأرقام تتقال لك قبل ما نكمل. |
| مفتاح Claude يتسرّب | ملف على الجهاز لصاحبه بس (0600)، ميتكتبش في الصفحة ولا في المحادثة ولا في المستودع (قاعدة 5). |
| خصوصية ملفات الشركة | على الجهاز: مفيش حاجة بتطلع منه غير اللي Claude بيقراه وقت شغله (زي السحابة النهارده). البرنامج بيسمع لجهازك بس (127.0.0.1) وبكلمة سر للجلسة. |
| اتقطع النور أو البرنامج اتقفل في نص خطوة | كل خطوة بتتكمل من حيث وقفت (موجود ومختبر)، والاختبار بيقتل البرنامج عمدًا. |
| ميزة «تثبيت الصفحة» مش مفتوحة على حسابك | هي تجربة جانبية؛ الخطة مش معتمدة عليها. |
| الخطة نفسها بتاكل الليمت | مرحلة مرحلة، وكل مرحلة تنفع لوحدها؛ نقف بعد أي واحدة. |

## 10. القرارات المطلوبة منك (خمسة)

| # | القرار | رأيي |
|---|---|---|
| 1 | جهازك: **Windows ولا Mac؟** | — (محتاج إجابتك؛ Mac أقرب لأنه متجهّز) |
| 2 | Claude على الجهاز: **يستنى اشتراكك، ولا مفتاح مدفوع، ولا الاتنين؟** | الاتنين: الافتراضي يستنى اشتراكك، والمفتاح اختياري لما متحبّش تستنى. |
| 3 | في السحابة: زرار **«نفّذ حتى القرار دون توقف»** جنب «التالي»؟ (بيغيّر قاعدتك بتاعة 3/12 «تبويب بتبويب» لمن يختاره بس) | أيوه كاختيار؛ الافتراضي يفضل زي ما هو. |
| 4 | في السحابة: **منبّه دوري** يخدم الطلبات المستنية؟ وكل قد إيه؟ | أيوه، كل 3 ساعات. |
| 5 | البرنامج المستقل **ليك أنت بس، ولا لعملاء كمان؟** | ليك الأول. ده بيقرر حجم المرحلة 4 وهل 3ب لازم دلوقتي. |

## 11. اللي مش هيتغيّر

- البرنامج السحابي هو الخط الأساسي، ومفيش حاجة منه هتتشال.
- كل ملفاتك وأوراقك وسجلاتك في الصفحة زي ما هي.
- القواعد كلها سارية: بيانات الشركة في مساحة العمل بس، مفيش نشر جديد من غير كلمتك، مفيش حاجة توصلك من غير اختبار، ومفيش جزء جديد يبدأ من غير «ابدأ».

---

## Appendix for the operator (the session that builds it)

Nothing here is built until he says «ابدأ» (rule 14). Before each stage, tell him in chat what of it cannot be tested from the cloud session (rule 13).

### Verified facts the plan rests on (13/12, tree `388977f`)
- `steps/index.html:5503–5510` — `window.claude.hot` (optional) and `window.claude.use(n)` for `db, sample, assets, comments, mcp, downloads`; nothing else reaches the host. Outside addresses the page loads: Google Fonts CSS, pdf.js 4.10.38 from cdnjs/jsdelivr (the tests already serve sha-pinned local copies: `PDFJS_SHA`).
- `tests/test_steps_page.py` `STAND_IN` — the six namespaces in ~75 lines: `db.doc/collection` (`set` replaces, `update` merges maps and needs the document, `delete` keeps nested documents, `onSnapshot` per collection of direct children), `assets.upload/list/delete` (closed type set, 20 MiB, quota), `comments.canSendToClaude/anchorFor/sendToClaude`, `mcp.callTool('Google Drive', search_files|get_file_metadata)`, `downloads.save`, `sample` + `limits` + `json`. `SKELETON` is the publish wrapper byte for byte.
- `steps/driver.py` — docstring: "Nothing here reaches the network or the page"; `nxt()` prints one JSON object (`do`: `run` | `continue` | `wait` | `fix` | `review` | `gaps` | null, with `step`, `request`, `refused`, `interrupted`, `files`, `write`, `update`); `CLAUDE_PART = (7, 8)`; `view` writes `views/<n>.json`; `keep`/`kept`/`restore` move a dossier between machines; Linux-only: `/proc/<pid>/cmdline|cwd` (guarded by `Path('/proc/self').exists()`), `SIGSTOP/SIGCONT/SIGKILL` in `cancel`.
- `engine/dossier_engine/combined/decide/run.py` — step 7 through the Claude API: tasks `documents, product, pi, review, sequence`, `Budget` (default 25 USD, `EBOX_CLAUDE_BUDGET_USD`), resumable (`decide.json`, `decide/log.jsonl`), no key → "goes on with its rules alone, and says so". `decide/tool.py` is the same store driven by a session. `combined/build.py` — "Who writes: Claude, in the desk's work session": no API loop for step 8 yet (its CLI verbs — `list, docs, brief, pages, view, write, generate, cannot, later, redo, ask, finish` — are the tool set such a loop would offer).
- `engine/dossier_engine/combined/mac/app.py` — a local page on 127.0.0.1 with a start token, the key in a 0600 file, stages in their own process, resume; `mac/build-runtime.sh` — conda env (Python 3.13, tesseract 5.3.4 + tessdata_fast 4.1.0 ara/eng, ghostscript 10.02.1, poppler 24.02.0), pip `mac/requirements.txt`, LibreOffice 24.2.7.2, Playwright's Chromium shell; workflow `.github/workflows/ebox-mac.yml`. Older desktop workflow (Windows + Mac zips): `.github/workflows/dossier-desktop.yml`.
- The store has two doors only: the page in his browser, and the session's `ArtifactData` / `Artifact` / `ArtifactComments` tools. A webhook (`watch_url`) or a scheduled task wakes a Claude turn; neither runs code without one. No design here may use any other credential found in the container.
- Platform options read on 13/12 (runtime contract 0.2.100, `desktop.d.ts`, `sample.d.ts`): `desktop` installs the artifact from the Claude desktop app (Windows, macOS); `"full-access"` gives `fs`, `childProcess.spawn/exec`, `pty`, `shell`; allowed only on an artifact of his own organization; processes end when the window closes or the page reloads; `fs.readFile` has a size cap; the API resolves only in the installed window. `sample` with `tools` allows "a handful of rounds" per call, 256 KiB of input, never from a loop or timer — not a substitute for step 7. The session can attach to a folder on his computer (`list_computer_folders`, `request_computer_folder`) while the Claude desktop app serves it.

### Components to add (names are proposals)
1. `steps/pending.py` or `driver.py pending <store dir>` — every unserved request across dossiers from saved store documents (`runs`, `reads`, room notes, gap files), oldest first; STEPS.md §3 gains "0. catch up". (Stage 0.1)
2. Page: a waiting line computed from the request's own saved time (his browser's clock on both sides, never this machine's); the mark «ينتظر Claude» and its reasons. (0.2, and stage 2)
3. `driver.py chain <dir> <from> <to>` — the program's steps back to back in one detached process, as `restore` already does, stopping at a step that needs him or Claude; records sent at the next wake by the catch-up. (0.4)
4. `.ebox` — a store-only zip: `manifest.json` (format version, sheet id, program commit, made at), the two sheets, `runs/<sid>`, `runs/<sid>/steps/*`, `kept/<sid>` and its file, `said.txt`, room notes and marks, the input list with sha256 (the inputs themselves optional). Export in the page (`downloads`), import in the page (file input → store) then `restore`; `moved` stamp on the source for a move. (Stage 1; replaces task #92's design)
5. `local/store.py` + `local/server.py` — 127.0.0.1, start token, same origin for the page, `SKELETON` wrapper, the `claude` shim as a served script backed by JSON files and a blob folder (no size cap), snapshots by long-poll or SSE, pdf.js and fonts bundled. `mcp` → a folder of this computer; `comments.sendToClaude` → the request queue; `sample` → null without a key. (Stage 2)
6. `local/runner.py` — per dossier: store → `said` → `next` → `run` (detached, pid kept) → `view` → store; Claude's parts become `waiting_claude` with a reason; no dossier logic. The cloud session calls the same module for its courier work. (Stage 2)
7. Portable process control in `driver.py` (`psutil` or per-platform helpers) for `alive`, `cancel`, hold and release. (Stage 2, needed for Windows)
8. `combined/build_api.py` — the step-8 writer through the API, modelled on `decide/run.py` (same `Budget`, `Stop`, log, resume), and the same for room answers and fix rounds. (Stage 3b)
9. Packaging: `mac/` re-pointed at the steps page + runner; `win/` runtime and `.github/workflows/ebox-win.yml`; each build runs `selftest` on the runner (fixture dossier offline, an Arabic scanned page, a 300-character path). (Stage 4)

### Test matrix (one suite, every shell)
| Suite | stand-in (today) | local server | packaged, CI runners |
|---|---|---|---|
| `tests/test_steps_page.py` and the three page suites | yes | parametrize `serve()` to the real local store | smoke subset |
| `tests/test_steps_driver.py`, engine suites | yes | same | selftest |
| offline proof (no socket leaves the host) | — | new | new |
| resume after kill -9 mid-step | driver level today | through the runner | selftest |
| `.ebox` round trip, records byte-equal | new | new | — |
| live Claude by key | — | one approved live run on a made-up dossier | — |

### Order of work and what to say before each stage
0 → 1 → 2 → 3a → 4 (his machine type only) → 3b. Before 3a on his machine, before 4, and before the installed-page pilot: say plainly that the last mile cannot be tested from the cloud session and needs him. Before 3b: a live run costs money and needs `ANTHROPIC_API_KEY` set by him as an environment variable of the cloud environment (handbook, «The environment»: never pasted in chat, never printed; say the cost before every billed run). Stage 0.1 turns the handbook's 12/12 lesson (list the open threads before a turn ends) into code run at every wake.

### Open decisions (his): machine type; wait / key / both; chain button; scheduled check and its interval; himself or clients.
