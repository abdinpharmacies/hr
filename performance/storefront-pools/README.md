# توزيع عمال Odoo للمتجر

إعدادات تشغيل تجريبية لتخصيص مجموعة للكتالوج ومجموعة للسلة والشراء ومجموعة للمهام الخلفية. المجموعات تشغّل نفس نسخة Odoo وتتصل بنفس PostgreSQL وتستخدم نفس `data_dir`، بما فيه الجلسات والملفات على نفس المضيف. يتحقق Odoo من السعر والمخزون والحجز والصلاحيات في مسار الطلب المعتاد.

| المجموعة | عمال HTTP | عمال cron | القناة | منفذ HTTP | وزن CPU المقترح |
| --- | ---: | ---: | --- | ---: | ---: |
| الكتالوج | 4 | 0 | `root:0` | 19630 | 100 |
| الشراء | 1 | 0 | `root:0` | 19632 | 200 |
| الخلفية | 1 | 1 | `root:1` | 19634 | 25 |

يحجز التوزيع التجريبي عامل HTTP للشراء. كل العمليات تتشارك أنوية المضيف وPostgreSQL. `CPUWeight=300` هو وزن المجموعة أمام المجموعات الشقيقة في systemd عند التزاحم، ووزن كل خدمة نسبي لبقية خدمات المجموعة. حساب ميزانية الذاكرة واتصالات PostgreSQL يشمل عمال HTTP وcron وgevent وأي خدمات Odoo أخرى تشارك القاعدة. [دليل نشر Odoo 19](https://www.odoo.com/documentation/19.0/administration/on_premise/deploy.html)

## تركيب الإعدادات في بيئة تجريبية

1. استخدم نسخة قاعدة تجريبية واسم مضيف تجريبيًا. ضع الإعداد المشترك في `/etc/odoo/storefront/odoo.conf` وملفات الأدوار الثلاثة في نفس المجلد. راجع اختيار القاعدة و`dbfilter` و`list_db` والصلاحيات على `data_dir` وميزانية اتصالات PostgreSQL. احتفظ بإضافات `server_wide_modules` الحالية وأضف `integration_queue_job` بعد التحقق من تثبيته على القاعدة المستهدفة.
2. ثبّت القالب `odoo-storefront@.service` وملف `system-storefront.slice` ومجلدي الأولوية في مسار وحدات systemd. راجع المستخدم `odoo19` ومسارات Python وOdoo ومنافذ HTTP وgevent الستة. افحص الوحدات بـ`systemd-analyze verify` ثم حمّل الوحدات وابدأ الأدوار `catalog` و`purchase` و`background`. شغّل مجدول Odoo ومرسل الطابور في خدمة واحدة لكل قاعدة. عند الانتقال من خدمة موجودة، نسّق إيقاف المجدول والمرسل السابقين مع تشغيل الخلفية الجديدة.
3. حمّل `nginx-http.conf` في سياق `http` وضع `nginx-odoo-headers.conf` في `/etc/nginx/snippets/storefront-pools/`. ادمج `nginx-public.conf` داخل خادم HTTPS مع إعدادات الموقع الحالية، وراجع تداخل `location` قبل إعادة التحميل. استخدم `nginx-internal.conf` على مستمع loopback مخصص لوظائف المراقبة مع إعداد اعتمادها الحالي. افحص التهيئة الفعلية باستخدام `nginx -t` قبل إعادة التحميل.
4. افحص الكتالوج باللغتين، انتقال نفس الجلسة والسلة بين المجموعتين، حجز المخزون، بدء إتمام الشراء، ردود الدفع الاختبارية، والمهام الخلفية. افحص كذلك أن موزع الطابور ومسارات جمع مؤشرات المراقبة الداخلية ترجع `404` عبر المضيف العام. تحقق من الضغط على كل مجموعة ومن زمن انتظار الطابور.

لو هتستخدم `ab_ecommerce_monitoring`، عيّن `AB_MONITOR_DATABASE` و`AB_MONITOR_TOKEN` و`PROMETHEUS_MULTIPROC_DIR` في ملفات `catalog.monitor.env` و`purchase.monitor.env` و`background.monitor.env`. خصّص مجلدًا مستقلًا قابلًا للكتابة لكل مجموعة. اضبط Prometheus على جمع `/catalog/ab/monitoring/metrics` و`/purchase/ab/monitoring/metrics` و`/ab/monitoring/metrics` من مستمع المراقبة المحلي، مع اسم المجموعة لكل هدف. وجّه تحديث لقطة مؤشرات الأعمال إلى `/ab/monitoring/refresh` عبر نفس المستمع عشان يتنفذ في مجموعة الخلفية.

يوجه Nginx قراءات الكتالوج المعروفة إلى عمال الكتالوج. توجّه كل عمليات الكتابة والمسارات غير المصنفة إلى مجموعة الشراء. يتصل موجه الطابور بالخلفية مباشرة على loopback، ويذهب WebSocket إلى عامل gevent الخاص بالشراء. يدير Odoo عملياته الفرعية، ويعيد systemd تشغيل الخدمة عند فشل عمليتها الرئيسية. إذا أصبحت مجموعة HTTP كلها غير متاحة، تُرجع مساراتها خطأ مؤقتًا. يظل عامل الشراء مخصصًا لمساراته عند تعطل الكتالوج.

للتراجع، أعد خادم Nginx إلى عنوان خدمة Odoo السابق بعد التأكد من استجابتها، ثم أوقف مجموعات الاختبار. أعد تشغيل المجدول ومرسل الطابور السابقين بعد التأكد من توقف نظيريهما في مجموعة الخلفية. استمر في استخدام مخزن الجلسات وملفات المرفقات نفسه طوال الانتقال.

## إعادة تجربة المقارنة

يتوقع `checkout-under-catalog.js` بوابة الاختبار على `127.0.0.1:19621` داخل شبكة معزولة. تتأكد الأداة من علامة `storefront-pools-20261201` في `/.well-known/ab-worker-pool-lab` ومن مجموعة ومستمع Odoo الفعليين في كل استجابة. جهّز ملف JSON لمنتجات اصطناعية متاحة للبيع بمفاتيح `template` و`variant` و`name`. عرّف `MODE=shared` لخمس عمليات HTTP مشتركة أو `MODE=split` لتوزيعها، و`PROFILE=smoke` أو `PROFILE=load`، و`FIXTURE` و`REPORT` بمسارات الملفات. التقط مؤشرات موارد المضيف وPostgreSQL مع كل تشغيل. تجربة الشراء تنتهي عند عرض نموذج العنوان.

أضف داخل خادم Nginx المخصص للاختبار:

```nginx
add_header X-Ab-Lab-Pool $storefront_pool always;
add_header X-Ab-Lab-Backend $upstream_addr always;

location = /.well-known/ab-worker-pool-lab {
    default_type text/plain;
    return 200 storefront-pools-20261201;
}
```

في التشغيل المشترك غيّر وجهة كل قراءات الكتالوج في `map` إلى `storefront_purchase` وشغّل هذا المستمع بخمسة عمال HTTP. في التشغيل المقسّم استخدم `map` الأصلي ومستمعي الكتالوج والشراء. نفّذ `PROFILE=smoke` قبل الحمل، ثم شغّل `k6 run --no-usage-report --out json=/tmp/storefront-pools-raw.json performance/storefront-pools/checkout-under-catalog.js` بمتغيرات التجربة. اختر مسارات نتائج مختلفة لكل تشغيل.

استخدم `WORKLOAD=priority` لقياس `/shop/category` و`/shop/category?deal=discount` بشكل مستقل باللغتين والتحقق من حالة فلتر الخصومات. مجموعة الكتالوج تستقبل المسارين، وNginx يمرر الاستعلام إلى Odoo. الوضع الافتراضي `WORKLOAD=browse` يقيس الكتالوج والبحث وصفحة المنتج.
