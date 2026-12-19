"""Append missing entries from the Odoo-exported POT; retain existing translations."""
import re
import polib
from pathlib import Path
from babel.messages.pofile import read_po

root = Path(__file__).resolve().parents[2] / 'ab_tax_eta_archive/i18n'
pot = polib.pofile(str(Path(__file__).with_name('ab_tax_eta_archive.pot')))
translations = {
    'Archive Timezone': 'المنطقة الزمنية للأرشيف',
    'Current Day Coverage': 'تغطية اليوم الحالية',
    'Submission Coverage Timezone': 'المنطقة الزمنية لتغطية التقديمات',
    'Timezone used for invoice and receipt fetch days, archive issue dates and Excel reports.': 'المنطقة الزمنية المستخدمة لأيام جلب الفواتير والإيصالات وتواريخ الإصدار في الأرشيف وتقارير Excel.',
    'First submission date to retrieve invoices in the archive timezone.': 'أول تاريخ تقديم لجلب الفواتير بتوقيت الأرشيف.',
    'First submission date to retrieve receipts in the archive timezone.': 'أول تاريخ تقديم لجلب الإيصالات بتوقيت الأرشيف.',
    'Hourly submissions': 'التقديمات بالساعة',
    'Waiting for submission coverage in the archive timezone on %(date)s.': 'بانتظار تغطية التقديمات بتوقيت الأرشيف في %(date)s.',
    'ETA returned a document outside the requested interval.': 'أرجعت مصلحة الضرائب مستندًا خارج الفترة المطلوبة.',
    'Invoice Start Date': 'تاريخ بدء جلب الفواتير',
    'Receipt Start Date': 'تاريخ بدء جلب الإيصالات',
    'First UTC submission date to retrieve invoices.': 'أول تاريخ تقديم بتوقيت UTC لجلب الفواتير.',
    'First UTC submission date to retrieve receipts.': 'أول تاريخ تقديم بتوقيت UTC لجلب الإيصالات.',
    'Dedicated Receipt ERP': 'نظام ERP مستقل للإيصالات',
    'Taxpayer ERP': 'نظام المكلف الضريبي',
    'POS Device': 'جهاز نقطة البيع',
    'Receipt Authentication': 'مصادقة الإيصالات',
    'Invoice API': 'واجهة الفواتير',
    'Receipt API': 'واجهة الإيصالات',
    'POS Device Authentication': 'مصادقة جهاز نقطة البيع',
    'Invoice Client Secret': 'سر عميل الفواتير',
    'Receipt Client Secret': 'سر عميل الإيصالات',
    'Configure ETA credentials before retrieving export details.': 'اضبط بيانات اعتماد مصلحة الضرائب قبل استرجاع تفاصيل التصدير.',
    'Configure all ETA POS authentication headers.': 'اضبط جميع بيانات مصادقة نقطة البيع الضريبية.',
    'ETA authentication returned no access token.': 'لم تُرجع مصادقة مصلحة الضرائب رمز وصول.',
    'ETA returned an invalid JSON response.': 'أرجعت مصلحة الضرائب استجابة JSON غير صالحة.',
    'Taxpayer ERP shares the invoice credentials. Dedicated Receipt ERP uses separate ERP credentials for receipt searches, details and packages. POS Device uses device credentials for searches and details. Both ERP profiles must belong to the same taxpayer.':
        'يشارك نظام المكلف الضريبي بيانات اعتماد الفواتير. يستخدم نظام ERP مستقل للإيصالات بيانات اعتماد منفصلة للبحث عن الإيصالات وجلب تفاصيلها وحزمها. يستخدم جهاز نقطة البيع بيانات اعتماد الجهاز للبحث والتفاصيل. يجب أن ينتمي النظامان إلى المكلف الضريبي نفسه.',
    'Test Invoice Authentication': 'اختبار مصادقة الفواتير',
    'Test Receipt Authentication': 'اختبار مصادقة الإيصالات',
    'ETA Authentication': 'مصادقة مصلحة الضرائب',
    'ETA issued an access token successfully.': 'أصدرت مصلحة الضرائب رمز الوصول بنجاح.',
    'ETA authentication is busy or temporarily limited. Try again later.':
        'مصادقة مصلحة الضرائب مشغولة أو مقيدة مؤقتًا. حاول مرة أخرى لاحقًا.',
    'ETA Connection State': 'حالة اتصال مصلحة الضرائب',
    'ETA connection state must be unique.': 'يجب أن تكون حالة اتصال مصلحة الضرائب فريدة.',
    'Access Tokens': 'رموز الوصول',
    'Next Request At': 'موعد الطلب التالي',
    'Key': 'المفتاح',
    'Fetch Day Again': 'إعادة جلب اليوم',
    'Retrieval is busy. Try again after the current step.': 'الاسترجاع جارٍ. أعد المحاولة بعد انتهاء الخطوة الحالية.',
    'Choose a recent receipt submission day on an active connection.': 'اختر يوم تقديم إيصالات حديثًا لاتصال نشط.',
    'The receipt day is queued for a full search.': 'تمت جدولة بحث كامل عن إيصالات اليوم المحدد.',
    'ETA receipt checkpoint passed the reported final page.':
        '\u062a\u062c\u0627\u0648\u0632\u062a \u0646\u0642\u0637\u0629 \u0627\u0633\u062a\u0626\u0646\u0627\u0641 \u0625\u064a\u0635\u0627\u0644\u0627\u062a \u0627\u0644\u0636\u0631\u0627\u0626\u0628 \u0622\u062e\u0631 \u0635\u0641\u062d\u0629 \u0645\u0639\u0644\u0646\u0629.',
    'ETA receipt page count does not match the reported final page.':
        '\u0644\u0627 \u064a\u062a\u0637\u0627\u0628\u0642 \u0639\u062f\u062f \u0635\u0641\u062d\u0627\u062a \u0625\u064a\u0635\u0627\u0644\u0627\u062a \u0627\u0644\u0636\u0631\u0627\u0626\u0628 \u0645\u0639 \u0622\u062e\u0631 \u0635\u0641\u062d\u0629 \u0645\u0639\u0644\u0646\u0629.',
    'ETA rejected a later receipt page near the result limit. Retrying narrower time ranges. Original error: %s':
        '\u0631\u0641\u0636\u062a \u0645\u0635\u0644\u062d\u0629 \u0627\u0644\u0636\u0631\u0627\u0626\u0628 \u0635\u0641\u062d\u0629 \u0625\u064a\u0635\u0627\u0644\u0627\u062a \u0644\u0627\u062d\u0642\u0629 \u0642\u0631\u0628 \u062d\u062f \u0627\u0644\u0646\u062a\u0627\u0626\u062c. \u0633\u062a\u062a\u0645 \u0625\u0639\u0627\u062f\u0629 \u0627\u0644\u0645\u062d\u0627\u0648\u0644\u0629 \u0628\u0646\u0637\u0627\u0642\u0627\u062a \u0632\u0645\u0646\u064a\u0629 \u0623\u0636\u064a\u0642\u0629. \u062a\u0641\u0627\u0635\u064a\u0644 \u062e\u0637\u0623 \u0645\u0635\u0644\u062d\u0629 \u0627\u0644\u0636\u0631\u0627\u0626\u0628: %s',
    'ETA rejected a later receipt page near the result limit. Retrying narrower time ranges.':
        '\u0631\u0641\u0636\u062a \u0645\u0635\u0644\u062d\u0629 \u0627\u0644\u0636\u0631\u0627\u0626\u0628 \u0635\u0641\u062d\u0629 \u0625\u064a\u0635\u0627\u0644\u0627\u062a \u0644\u0627\u062d\u0642\u0629 \u0642\u0631\u0628 \u062d\u062f \u0627\u0644\u0646\u062a\u0627\u0626\u062c. \u0633\u062a\u062a\u0645 \u0625\u0639\u0627\u062f\u0629 \u0627\u0644\u0645\u062d\u0627\u0648\u0644\u0629 \u0628\u0646\u0637\u0627\u0642\u0627\u062a \u0632\u0645\u0646\u064a\u0629 \u0623\u0636\u064a\u0642.',
    'ETA receipt results remain inconsistent within one millisecond. Retry this retrieval after ETA stabilizes.':
        'نتائج إيصالات الضرائب ما زالت غير متسقة داخل جزء من الألف من الثانية. أعد محاولة الاسترجاع بعد استقرار بيانات الضرائب.',
    'Detail Raw Json': 'بيانات التفاصيل الأصلية بصيغة JSON',
    'Telegram Retry At': 'موعد إعادة محاولة الإرسال إلى تيليجرام',
    'ETA financial amount is missing or invalid.': 'القيمة المالية الواردة من الضرائب مفقودة أو غير صالحة.',
    'ETA financial amount is not finite.': 'القيمة المالية الواردة من الضرائب ليست رقمًا محدودًا.',
    'ETA detail UUID does not match the requested document.':
        'معرّف تفاصيل الضرائب لا يطابق المستند المطلوب.',
    'Retrieval not started for %(date)s; awaiting the retrieval job.':
        'لم يبدأ الاسترجاع ليوم %(date)s؛ بانتظار مهمة الاسترجاع.',
    'Retrieval %(date)s: %(state)s. Next retry: %(retry)s. %(error)s':
        'استرجاع %(date)s: %(state)s. المحاولة التالية: %(retry)s. %(error)s',
    'Checkpoint': 'نقطة الاستئناف', 'Completed At': 'اكتمل في',
    'Created by': 'أنشئ بواسطة', 'Created on': 'تاريخ الإنشاء',
    'Detail Json': 'تفاصيل JSON', 'Details incomplete': 'التفاصيل غير مكتملة',
    'Display Name': 'الاسم المعروض', 'ETA Archive Configuration': 'إعداد أرشيف الضرائب',
    'ETA Daily Retrieval': 'الاسترجاع اليومي للضرائب', 'ETA Invoice': 'فاتورة الضرائب',
    'ETA Receipt': 'إيصال الضرائب', 'Export Format Version': 'إصدار تنسيق التصدير',
    'File generated': 'تم إنشاء الملف', 'File generation failed': 'فشل إنشاء الملف',
    'Generation Error': 'خطأ إنشاء الملف', 'Generation State': 'حالة إنشاء الملف',
    'ID': 'المعرّف', 'Importing': 'جارٍ الاستيراد', 'Internal': 'داخلي',
    'Invoice Client': 'عميل الفواتير', 'Issuer': 'المصدر', 'Last Error': 'آخر خطأ',
    'Last Updated by': 'آخر تحديث بواسطة', 'Last Updated on': 'تاريخ آخر تحديث',
    'Next Attempt At': 'موعد المحاولة التالية', 'No records': 'لا توجد سجلات',
    'Only one ETA retrieval is allowed for each day and stream.':
        'يسمح بعملية استرجاع ضريبية واحدة فقط لكل يوم ونوع واتجاه.',
    'Package': 'الحزمة', 'Partial': 'مكتمل جزئيًا', 'Raw Json': 'بيانات JSON الأصلية',
    'Receipt Client': 'عميل الإيصالات', 'Receipt Issue Dates Json': 'تواريخ إصدار الإيصالات بصيغة JSON',
    'Receiver': 'المستلم', 'Retrieval incomplete': 'الاسترجاع غير مكتمل',
    'Safety Delay Hours': 'مهلة الأمان بالساعات',
    'Safety delay must be between 0 and 8760 hours.': 'يجب أن تكون مهلة الأمان بين صفر و8760 ساعة.',
    'Send to Telegram': 'إرسال إلى تيليجرام', 'Sync': 'الاسترجاع',
    'Telegram Chat': 'محادثة تيليجرام', 'Telegram Message': 'رسالة تيليجرام',
    'Available': 'متاح', 'Preparing': 'جارٍ التجهيز', 'Preparation failed': 'فشل التجهيز',
    'Expired or deleted': 'منتهي الصلاحية أو محذوف', 'Package not found': 'الحزمة غير موجودة',
    'Remote Error': 'خطأ مصلحة الضرائب', 'Remote Status': 'حالة الحزمة لدى مصلحة الضرائب',
    'Status Checked At': 'وقت فحص الحالة', 'Status Page': 'صفحة فحص الحالة',
    'Generate Files': 'إنشاء الملفات', 'Generation Requested': 'إنشاء الملفات مطلوب',
    'Generation Retry At': 'موعد إعادة محاولة إنشاء الملفات',
    'ETA failed to prepare package %(package)s.': 'فشلت مصلحة الضرائب في تجهيز الحزمة %(package)s.',
    'ETA package %(package)s has expired or was deleted.':
        'انتهت صلاحية الحزمة %(package)s لدى مصلحة الضرائب أو تم حذفها.',
    'ETA package %(package)s was not found; verify its ID and credentials.':
        'لم يتم العثور على الحزمة %(package)s؛ تحقق من معرفها وبيانات الاتصال.',
    'ETA package status response is invalid.': 'استجابة حالة الحزمة من مصلحة الضرائب غير صالحة.',
    'Request History': 'سجل طلبات الحزمة',
    'File Content Digest': 'بصمة محتوى الملف', 'File Rows': 'صفوف الملف',
    'Archived Documents': 'المستندات المؤرشفة', 'Detail Errors': 'أخطاء التفاصيل',
    'Detail Job Enabled': 'مهمة جلب التفاصيل مفعلة', 'Detail Queue Progress': 'تقدم قائمة جلب التفاصيل',
    'Detail Retrieval': 'جلب التفاصيل', 'Details Fetched in Last Batch': 'التفاصيل التي تم جلبها في آخر دفعة',
    'Details Pending': 'التفاصيل المعلقة', 'Details Ready': 'التفاصيل الجاهزة',
    'Exported Rows': 'الصفوف المصدرة', 'Fetch Missing Details': 'جلب التفاصيل الناقصة',
    'Last Batch Duration (Seconds)': 'مدة آخر دفعة (بالثواني)',
    'Last Batch Rows per Minute': 'صفوف آخر دفعة في الدقيقة',
    'Last Detail Attempt': 'آخر محاولة لجلب التفاصيل', 'Last Detail Error': 'آخر خطأ في التفاصيل',
    'Last Scheduled Detail Run': 'آخر تشغيل مجدول للتفاصيل', 'Next Detail Run': 'التشغيل القادم لجلب التفاصيل',
    'ETA package renewal limit reached; verify the request in the ETA portal.':
        'تم بلوغ الحد الأقصى لتجديد الحزمة؛ تحقق من الطلب في بوابة مصلحة الضرائب.',
}
for language in ('ar', 'ar_001'):
    path = root / (language + '.po')
    text = path.read_text(encoding='utf-8')
    existing = polib.pofile(str(path))
    count = 0
    for message in pot:
        if not message.msgid:
            continue
        entry = existing.find(message.msgid)
        if not entry:
            if message.msgid not in translations:
                raise RuntimeError('Missing Arabic translation: ' + message.msgid)
            entry = polib.POEntry(msgid=message.msgid, msgstr=translations[message.msgid],
                                 occurrences=message.occurrences, comment=message.comment,
                                 flags=message.flags)
            text = text.rstrip() + '\n\n' + str(entry)
            count += 1
        elif message.msgid in translations or message.msgid in ('ETA Retrievals', 'Ready'):
            # Babel discards Odoo's model references because they contain colons.
            # Merge references using polib while leaving existing prose untouched.
            missing = [occ for occ in message.occurrences if occ not in entry.occurrences]
            if missing:
                marker = 'msgid "' + message.msgid + '"'
                refs = ['#: ' + occurrence + (':' + number if number else '')
                        for occurrence, number in missing]
                at = text.index(marker)
                text = text[:at] + '\n'.join(refs) + '\n' + text[at:]
    path.write_text(text.rstrip()+'\n', encoding='utf-8')
    catalog = read_po(open(path, 'rb'), locale=language)
    errors = [(message.id, list(message.check(catalog))) for message in catalog]
    errors = [(key, error) for key, error in errors if error]
    if errors:
        raise RuntimeError(errors)
    print(language, 'appended', count, 'entries; references merged; Babel format checks passed')
