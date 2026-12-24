from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import Workbook

from core.models import (
    AutoReply,
    Campaign,
    Contact,
    MessageLog,
    MessageTemplate,
    Settings,
    WhatsAppAccount,
)
from core.phone import (
    PhoneError,
    format_phone_display,
    is_valid_phone,
    normalize_phone,
    phone_search_digits,
    wa_link,
)
from core.services.autoreply import find_matching_reply
from core.services.campaign import (
    interruptible_sleep,
    reset_stuck_campaigns,
    start_campaign_worker,
    stop_campaign_worker,
)
from core.services.importer import export_contacts_csv, import_contacts, sample_contacts_xlsx
from core.templatetags.ui import fa_digits, gregorian_to_jalali, jalali


# --------------------------------------------------------------------------- tests helpers
def make_xlsx(rows, headers=("Name", "Phone Number")) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(list(headers))
    for row in rows:
        ws.append(list(row))
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


class PhoneUtilsTests(TestCase):
    def test_normalize_iranian_formats(self):
        self.assertEqual(normalize_phone("09121234567"), "989121234567")
        self.assertEqual(normalize_phone("+98 912 123 4567"), "989121234567")
        self.assertEqual(normalize_phone("00989121234567"), "989121234567")
        self.assertEqual(normalize_phone("9123456789"), "989123456789")
        self.assertEqual(normalize_phone("09121234567.0"), "989121234567")
        self.assertEqual(normalize_phone("۰۹۱۲۱۲۳۴۵۶۷"), "989121234567")

    def test_invalid_phone_raises(self):
        with self.assertRaises(PhoneError):
            normalize_phone("")
        with self.assertRaises(PhoneError):
            normalize_phone("12345")
        with self.assertRaises(PhoneError):
            normalize_phone("not-a-number")

    def test_phone_search_digits(self):
        self.assertEqual(phone_search_digits("۰۹۳۵"), "935")
        self.assertEqual(phone_search_digits("09351234567"), "9351234567")
        self.assertEqual(phone_search_digits("+98 912"), "98912")
        self.assertEqual(phone_search_digits("abc"), "")

    def test_validation_and_display(self):
        self.assertTrue(is_valid_phone("09121234567"))
        self.assertFalse(is_valid_phone("abc"))
        self.assertEqual(format_phone_display("989121234567"), "+98 912 123 4567")
        self.assertIn("wa.me/989121234567", wa_link("09121234567"))
        self.assertIn("text=", wa_link("09121234567", "سلام"))


class ModelTests(TestCase):
    def test_contact_normalizes_phone_and_is_unique(self):
        contact = Contact.objects.create(name="علی", phone="09121234567")
        self.assertEqual(contact.phone, "989121234567")
        self.assertEqual(contact.phone_display, "+98 912 123 4567")

    def test_template_render_replaces_variables(self):
        template = MessageTemplate.objects.create(
            name="خوش‌آمد", content="سلام {name} با شماره {phone} در تاریخ {date}"
        )
        contact = Contact.objects.create(name="سارا", phone="09351234567")
        rendered = template.render_for(contact)
        self.assertIn("سلام سارا", rendered)
        self.assertIn("989351234567", rendered)
        self.assertNotIn("{name}", rendered)
        self.assertIn("{name}", template.variables)

    def test_autoreply_match_types(self):
        contains = AutoReply(keyword="قیمت", match_type="contains")
        self.assertTrue(contains.matches("سلام قیمت محصول چنده؟"))
        exact = AutoReply(keyword="سلام", match_type="exact")
        self.assertTrue(exact.matches("سلام"))
        self.assertFalse(exact.matches("سلام خوبی؟"))
        starts = AutoReply(keyword="سلام", match_type="starts_with")
        self.assertTrue(starts.matches("سلام خوبی؟"))
        regex = AutoReply(keyword=r"^\d{4}$", match_type="regex")
        self.assertTrue(regex.matches("1234"))
        self.assertFalse(regex.matches("12a4"))

    def test_find_matching_reply_respects_priority(self):
        low = AutoReply.objects.create(keyword="قیمت", response="کم", priority=1, is_active=True)
        AutoReply.objects.create(keyword="قیمت", response="زیاد", priority=5, is_active=True)
        AutoReply.objects.create(keyword="تخفیف", response="غیرفعال", priority=0, is_active=False)
        match = find_matching_reply("قیمت محصولات")
        self.assertEqual(match.pk, low.pk)
        self.assertIsNone(find_matching_reply("تخفیف دارید؟"))

    def test_settings_singleton(self):
        first = Settings.objects.create(pk=5)
        second = Settings.get_solo()
        self.assertEqual(first.pk, 1)
        self.assertEqual(second.pk, 1)
        self.assertEqual(Settings.objects.count(), 1)

    def test_campaign_state_helpers(self):
        campaign = Campaign.get_default()
        campaign.mark_running()
        self.assertTrue(campaign.is_running)
        self.assertIsNotNone(campaign.started_at)
        campaign.mark_paused("خطای تست")
        self.assertEqual(campaign.status, "paused")
        self.assertEqual(campaign.last_error, "خطای تست")
        campaign.mark_completed()
        self.assertEqual(campaign.status, "completed")
        self.assertIsNotNone(campaign.finished_at)


class ImporterTests(TestCase):
    def test_import_xlsx_with_duplicates_and_invalid(self):
        content = make_xlsx(
            [
                ("علی", "09121234567"),
                ("علی تکراری", "09121234567"),
                ("سارا", "09351234567"),
                ("نامعتبر", "123"),
            ]
        )
        upload = SimpleUploadedFile(
            "contacts.xlsx", content, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        result = import_contacts(upload)
        self.assertEqual(result.imported, 2)
        self.assertEqual(result.duplicates, 1)
        self.assertEqual(result.invalid, 1)
        self.assertEqual(Contact.objects.count(), 2)
        self.assertTrue(Contact.objects.filter(phone="989121234567").exists())

    def test_import_csv_with_persian_headers(self):
        csv_data = "نام,شماره تلفن\nمحمد,۰۹۱۲۱۱۱۲۲۳۳\n".encode("utf-8-sig")
        upload = SimpleUploadedFile("contacts.csv", csv_data, content_type="text/csv")
        result = import_contacts(upload)
        self.assertEqual(result.imported, 1)
        self.assertEqual(result.invalid, 0)
        self.assertTrue(Contact.objects.filter(phone="989121112233").exists())

    def test_sample_and_export(self):
        Contact.objects.create(name="تست", phone="09120000000")
        self.assertGreater(len(sample_contacts_xlsx()), 100)
        csv_content = export_contacts_csv()
        self.assertIn("Name,Phone Number", csv_content)
        self.assertIn("989120000000", csv_content)


class TemplateTagTests(TestCase):
    def test_fa_digits(self):
        self.assertEqual(fa_digits(1234567890), "۱۲۳۴۵۶۷۸۹۰")

    def test_jalali_conversion(self):
        self.assertEqual(gregorian_to_jalali(2024, 3, 20), (1403, 1, 1))
        self.assertEqual(gregorian_to_jalali(2026, 3, 21), (1405, 1, 1))
        dt = timezone.make_aware(timezone.datetime(2024, 3, 20, 10, 30))
        self.assertIn("۱۴۰۳", jalali(dt))
        self.assertIn("فروردین", jalali(dt))


class PageAndViewTests(TestCase):
    def setUp(self):
        self.contact = Contact.objects.create(name="علی رضایی", phone="09121234567")
        self.template = MessageTemplate.objects.create(name="قالب تست", content="سلام {name}")
        self.reply = AutoReply.objects.create(keyword="سلام", response="سلام!")

    def test_pages_render(self):
        for url_name in ["dashboard", "accounts", "contacts", "messages", "autoreplies", "settings", "logs"]:
            response = self.client.get(reverse(url_name))
            self.assertEqual(response.status_code, 200, url_name)

    def test_dashboard_stats_json(self):
        response = self.client.get(reverse("get_stats"))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["pending"], 1)
        self.assertEqual(data["sent"], 0)
        self.assertIn("daily", data)
        self.assertIn("quota", data)

    def test_add_account_and_slug_collision(self):
        self.client.post(reverse("accounts"), {"name": "فروش ۱", "phone": "09120000001"})
        self.client.post(reverse("accounts"), {"name": "فروش ۱", "phone": ""})
        self.assertEqual(WhatsAppAccount.objects.count(), 2)
        account = WhatsAppAccount.objects.order_by("id").first()
        self.assertEqual(account.phone, "989120000001")
        paths = set(WhatsAppAccount.objects.values_list("session_path", flat=True))
        self.assertEqual(len(paths), 2)

    def test_add_contact_and_duplicate_rejected(self):
        response = self.client.post(
            reverse("add_contact"), {"name": "سارا", "phone": "09351234567"}, follow=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Contact.objects.filter(phone="989351234567").exists())
        self.client.post(reverse("add_contact"), {"name": "سارا", "phone": "09351234567"})
        self.assertEqual(Contact.objects.filter(phone="989351234567").count(), 1)

    def test_contact_import_view(self):
        upload = SimpleUploadedFile(
            "contacts.csv",
            "Name,Phone Number\nرضا,09131112233\n".encode("utf-8-sig"),
            content_type="text/csv",
        )
        response = self.client.post(reverse("contacts"), {"excel_file": upload}, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Contact.objects.filter(phone="989131112233").exists())

    def test_delete_and_reset_contacts(self):
        contact = self.contact
        contact.status = "failed"
        contact.save()
        self.client.post(reverse("reset_contacts"), {"mode": "failed"})
        contact.refresh_from_db()
        self.assertEqual(contact.status, "pending")
        self.client.post(reverse("delete_contact", args=[contact.pk]))
        self.assertFalse(Contact.objects.filter(pk=contact.pk).exists())
        self.client.post(reverse("clear_contacts"))
        self.assertEqual(Contact.objects.count(), 0)

    def test_template_and_autoreply_actions(self):
        self.client.post(
            reverse("messages"),
            {"name": "قالب دوم", "content": "متن تست", "is_active": "on"},
        )
        self.assertEqual(MessageTemplate.objects.count(), 2)
        self.client.post(reverse("toggle_template", args=[self.template.pk]))
        self.template.refresh_from_db()
        self.assertFalse(self.template.is_active)
        self.client.post(reverse("delete_template", args=[self.template.pk]))
        self.assertFalse(MessageTemplate.objects.filter(pk=self.template.pk).exists())

        self.client.post(
            reverse("autoreplies"),
            {"keyword": "ساعت", "response": "۹ تا ۱۸", "match_type": "contains", "priority": 2, "is_active": "on"},
        )
        self.assertEqual(AutoReply.objects.count(), 2)
        self.client.post(reverse("toggle_autoreply", args=[self.reply.pk]))
        self.reply.refresh_from_db()
        self.assertFalse(self.reply.is_active)
        self.client.post(reverse("delete_autoreply", args=[self.reply.pk]))
        self.assertFalse(AutoReply.objects.filter(pk=self.reply.pk).exists())

    def test_settings_view_updates(self):
        response = self.client.post(
            reverse("settings"),
            {
                "min_delay": 10,
                "max_delay": 20,
                "max_messages_per_hour": 5,
                "max_messages_per_day": 50,
                "batch_size": 3,
                "long_break_min": 60,
                "long_break_max": 120,
                "working_hours_start": 8,
                "working_hours_end": 22,
                "typing_delay_min": 10,
                "typing_delay_max": 50,
                "auto_reply_cooldown": 300,
                "headless": "on",
                "simulate_typing": "on",
                "auto_reply_enabled": "on",
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        settings_obj = Settings.get_solo()
        self.assertEqual(settings_obj.min_delay, 10)
        self.assertEqual(settings_obj.max_messages_per_day, 50)
        self.assertEqual(settings_obj.working_hours_end, 22)

    def test_settings_invalid_ranges(self):
        response = self.client.post(
            reverse("settings"),
            {
                "min_delay": 100,
                "max_delay": 10,
                "max_messages_per_hour": 100,
                "max_messages_per_day": 50,
                "batch_size": 5,
                "long_break_min": 60,
                "long_break_max": 30,
                "working_hours_start": 20,
                "working_hours_end": 8,
                "typing_delay_min": 50,
                "typing_delay_max": 10,
                "auto_reply_cooldown": 300,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "نباید بیشتر از")

    def test_exports_and_sample(self):
        response = self.client.get(reverse("export_contacts"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        response = self.client.get(reverse("sample_excel"))
        self.assertEqual(response.status_code, 200)
        MessageLog.objects.create(
            contact=self.contact, template=self.template, status="sent"
        )
        response = self.client.get(reverse("export_logs"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])

    def test_campaign_requires_prerequisites(self):
        response = self.client.post(reverse("start_campaign"), follow=True)
        self.assertEqual(response.status_code, 200)
        campaign = Campaign.get_default()
        self.assertEqual(campaign.status, "paused")
        self.assertContains(response, "اکانت متصل")

        # GET نباید مجاز باشد
        response = self.client.get(reverse("start_campaign"))
        self.assertEqual(response.status_code, 405)

    def test_campaign_start_validation_function(self):
        started, message = start_campaign_worker()
        self.assertFalse(started)
        self.assertIn("اکانت", message)

    def test_campaign_stop_view(self):
        campaign = Campaign.get_default()
        campaign.mark_running()
        response = self.client.post(reverse("stop_campaign"), follow=True)
        self.assertEqual(response.status_code, 200)
        campaign.refresh_from_db()
        self.assertEqual(campaign.status, "paused")

    def test_contact_filters_and_search(self):
        Contact.objects.create(name="سارا", phone="09351234567", status="sent")
        response = self.client.get(reverse("contacts"), {"status": "sent"})
        self.assertContains(response, "سارا")
        self.assertNotContains(response, "989121234567")
        response = self.client.get(reverse("contacts"), {"q": "0935"})
        self.assertContains(response, "سارا")
        self.assertNotContains(response, "989121234567")

    def test_utils_and_campaign_helpers(self):
        from core.services import campaign as campaign_service

        campaign_service._stop_event.clear()
        self.assertFalse(interruptible_sleep(0.01))
        campaign = Campaign.get_default()
        campaign.mark_running()
        reset_stuck_campaigns()
        campaign.refresh_from_db()
        self.assertEqual(campaign.status, "paused")
        # stop_campaign_worker باید بدون خطا اجرا شود
        self.assertIn("متوقف", stop_campaign_worker())
