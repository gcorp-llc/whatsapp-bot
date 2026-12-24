from __future__ import annotations

import csv
import logging
import threading
from datetime import timedelta

from django.contrib import messages
from django.db.models import Count, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.http import require_GET, require_POST
from django.views.generic import FormView, ListView, TemplateView

from .forms import (
    AutoReplyForm,
    ContactForm,
    ExcelImportForm,
    MessageTemplateForm,
    SettingsForm,
)
from .models import (
    AutoReply,
    Campaign,
    Contact,
    MessageLog,
    MessageTemplate,
    Settings,
    WhatsAppAccount,
)
from .phone import PhoneError, normalize_phone, phone_search_digits
from .services.bot import bot_manager
from .services.campaign import (
    is_worker_running,
    reset_stuck_campaigns,
    start_campaign_worker,
    stop_campaign_worker,
)
from .services.importer import (
    export_contacts_csv,
    import_contacts,
    sample_contacts_xlsx,
)

logger = logging.getLogger("core.views")

# وضعیت اتصال/خطای اکانت‌ها در حافظه (برای نمایش در پنل)
_connect_errors: dict[int, str] = {}
_qr_cache: dict[int, dict] = {}
_qr_locks: dict[int, threading.Lock] = {}
_qr_locks_guard = threading.Lock()


def _lock_for(pk: int) -> threading.Lock:
    with _qr_locks_guard:
        lock = _qr_locks.get(pk)
        if lock is None:
            lock = threading.Lock()
            _qr_locks[pk] = lock
        return lock


# ----------------------------------------------------------------------------- داشبورد
class DashboardView(TemplateView):
    template_name = "core/dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        settings_obj = Settings.get_solo()
        campaign = Campaign.get_default()
        now = timezone.now()
        hour_ago = now - timedelta(hours=1)
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

        status_counts = {
            row["status"]: row["count"]
            for row in Contact.objects.values("status").annotate(count=Count("id"))
        }
        total = sum(status_counts.values())
        sent = status_counts.get("sent", 0)
        failed = status_counts.get("failed", 0)
        invalid = status_counts.get("invalid", 0)
        pending = status_counts.get("pending", 0)

        sent_this_hour = MessageLog.objects.filter(status="sent", timestamp__gte=hour_ago).count()
        sent_today = MessageLog.objects.filter(status="sent", timestamp__gte=day_start).count()

        context.update(
            {
                "total_contacts": total,
                "sent_contacts": sent,
                "failed_contacts": failed,
                "invalid_contacts": invalid,
                "pending_contacts": pending,
                "connected_accounts": WhatsAppAccount.objects.filter(status="connected").count(),
                "total_accounts": WhatsAppAccount.objects.count(),
                "templates_count": MessageTemplate.objects.filter(is_active=True).count(),
                "autoreplies_count": AutoReply.objects.filter(is_active=True).count(),
                "settings": settings_obj,
                "campaign": campaign,
                "worker_running": is_worker_running(),
                "progress_percent": round(sent * 100 / total) if total else 0,
                "sent_this_hour": sent_this_hour,
                "sent_today": sent_today,
                "hour_quota_percent": min(
                    100, round(sent_this_hour * 100 / settings_obj.max_messages_per_hour)
                )
                if settings_obj.max_messages_per_hour
                else 0,
                "day_quota_percent": min(
                    100, round(sent_today * 100 / settings_obj.max_messages_per_day)
                )
                if settings_obj.max_messages_per_day
                else 0,
                "recent_logs": MessageLog.objects.select_related("contact", "account", "template")[:8],
                "active_nav": "dashboard",
            }
        )
        return context


# ----------------------------------------------------------------------------- اکانت‌ها
class AccountsView(ListView):
    model = WhatsAppAccount
    template_name = "core/accounts.html"
    context_object_name = "accounts"

    def get_queryset(self):
        return WhatsAppAccount.objects.all().annotate(
            sent_count=Count("logs", filter=Q(logs__status="sent"))
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["active_nav"] = "accounts"
        for account in context["accounts"]:
            account.connect_error = _connect_errors.get(account.pk, "")
            account.bot_loaded = bot_manager.is_bot_loaded(account.pk)
        context["account_errors"] = _connect_errors
        context["loaded_bots"] = [pk for pk in bot_manager.bots.keys()]
        return context

    def post(self, request, *args, **kwargs):
        name = (request.POST.get("name") or "").strip()
        phone = (request.POST.get("phone") or "").strip()
        if not name:
            messages.error(request, "نام اکانت را وارد کنید.")
            return redirect("accounts")

        base_slug = slugify(name, allow_unicode=False) or "account"
        session_path = base_slug
        suffix = 2
        while WhatsAppAccount.objects.filter(session_path=session_path).exists():
            session_path = f"{base_slug}-{suffix}"
            suffix += 1

        normalized_phone = None
        if phone:
            try:
                normalized_phone = normalize_phone(phone)
            except PhoneError as exc:
                messages.error(request, str(exc))
                return redirect("accounts")

        WhatsAppAccount.objects.create(name=name, phone=normalized_phone, session_path=session_path)
        messages.success(request, f"اکانت «{name}» با موفقیت اضافه شد.")
        return redirect("accounts")


def _connect_worker(account_pk: int, session_path: str):
    try:
        bot_manager.get_bot(account_pk, session_path)
        _connect_errors.pop(account_pk, None)
    except Exception as exc:
        logger.exception("خطا در اتصال اکانت %s: %s", account_pk, exc)
        _connect_errors[account_pk] = str(exc)
        try:
            account = WhatsAppAccount.objects.filter(pk=account_pk).first()
            if account and not bot_manager.is_bot_loaded(account_pk):
                account.mark_disconnected()
        except Exception:
            pass


@require_POST
def connect_account(request, pk):
    account = get_object_or_404(WhatsAppAccount, pk=pk)
    if account.status == "connected" and bot_manager.is_bot_loaded(pk):
        return JsonResponse({"status": "connected"})
    account.status = "scanning"
    account.save(update_fields=["status", "updated_at"])
    _connect_errors.pop(pk, None)
    _qr_cache.pop(pk, None)

    if not bot_manager.is_bot_loaded(pk):
        threading.Thread(
            target=_connect_worker,
            args=(account.pk, account.session_path),
            daemon=True,
            name=f"connect-{account.pk}",
        ).start()
    return JsonResponse({"status": "starting"})


@require_GET
def get_qr(request, pk):
    account = get_object_or_404(WhatsAppAccount, pk=pk)
    if pk in _connect_errors and not bot_manager.is_bot_loaded(pk):
        return JsonResponse({"status": "error", "message": _connect_errors[pk]})
    if not bot_manager.is_bot_loaded(pk):
        return JsonResponse({"status": "starting"})

    bot = bot_manager.get_bot(pk)
    if not bot:
        return JsonResponse({"status": "not_found"})

    lock = _lock_for(pk)
    if not lock.acquire(blocking=False):
        cached = _qr_cache.get(pk)
        if cached:
            return JsonResponse(cached["data"])
        return JsonResponse({"status": "starting"})

    try:
        cached = _qr_cache.get(pk)
        now_ts = timezone.now().timestamp()
        if cached and now_ts - cached["ts"] < 2.0:
            return JsonResponse(cached["data"])

        try:
            future = bot_manager.run_async(bot.get_qr_code())
            qr_data = future.result(timeout=45)
        except Exception as exc:
            logger.exception("خطا در دریافت QR اکانت %s: %s", pk, exc)
            return JsonResponse({"status": "error", "message": "خطا در دریافت QR کد"})

        if qr_data == "CONNECTED":
            account.mark_connected()
            response_data = {"status": "connected"}
        elif qr_data == "ERROR":
            response_data = {"status": "error", "message": "QR کد هنوز آماده نیست؛ کمی بعد دوباره تلاش کنید."}
        else:
            response_data = {"status": "qr", "qr": qr_data}

        if response_data["status"] == "qr":
            _qr_cache[pk] = {"ts": now_ts, "data": response_data}
        return JsonResponse(response_data)
    finally:
        lock.release()


@require_POST
def disconnect_account(request, pk):
    account = get_object_or_404(WhatsAppAccount, pk=pk)
    bot_manager.disconnect_bot(pk)
    account.mark_disconnected()
    _qr_cache.pop(pk, None)
    _connect_errors.pop(pk, None)
    messages.info(request, f"اتصال اکانت «{account.name}» قطع شد.")
    return redirect("accounts")


@require_POST
def delete_account(request, pk):
    account = get_object_or_404(WhatsAppAccount, pk=pk)
    bot_manager.disconnect_bot(pk)
    name = account.name
    account.delete()
    messages.success(request, f"اکانت «{name}» حذف شد.")
    return redirect("accounts")


@require_POST
def toggle_account_active(request, pk):
    account = get_object_or_404(WhatsAppAccount, pk=pk)
    account.is_active = not account.is_active
    account.save(update_fields=["is_active", "updated_at"])
    messages.success(
        request,
        f"اکانت «{account.name}» {'برای کمپین فعال' if account.is_active else 'از کمپین غیرفعال'} شد.",
    )
    return redirect("accounts")


# ----------------------------------------------------------------------------- مخاطبین
class ContactsView(ListView):
    model = Contact
    template_name = "core/contacts.html"
    context_object_name = "contacts"
    paginate_by = 25

    def get_queryset(self):
        queryset = Contact.objects.all()
        query = (self.request.GET.get("q") or "").strip()
        status = (self.request.GET.get("status") or "").strip()
        if query:
            phone_part = phone_search_digits(query)
            phone_filter = Q(phone__icontains=query)
            if phone_part:
                phone_filter |= Q(phone__icontains=phone_part)
            queryset = queryset.filter(Q(name__icontains=query) | phone_filter)
        if status in dict(Contact.STATUS_CHOICES):
            queryset = queryset.filter(status=status)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["form"] = ExcelImportForm()
        context["add_form"] = ContactForm()
        context["active_nav"] = "contacts"
        context["query"] = self.request.GET.get("q", "")
        context["status_filter"] = self.request.GET.get("status", "")
        context["status_choices"] = Contact.STATUS_CHOICES

        base = self.get_queryset()
        context["filtered_total"] = base.count()
        counts = {
            row["status"]: row["count"]
            for row in Contact.objects.values("status").annotate(count=Count("id"))
        }
        context["counts"] = {
            "all": sum(counts.values()),
            "pending": counts.get("pending", 0),
            "sent": counts.get("sent", 0),
            "failed": counts.get("failed", 0),
            "invalid": counts.get("invalid", 0),
        }
        query_params = self.request.GET.copy()
        query_params.pop("page", None)
        context["querystring"] = query_params.urlencode()
        return context

    def post(self, request, *args, **kwargs):
        form = ExcelImportForm(request.POST, request.FILES)
        if not form.is_valid():
            messages.error(request, "فایل ارسالی نامعتبر است: " + " ".join(
                error for errors in form.errors.values() for error in errors
            ))
            return redirect("contacts")

        try:
            result = import_contacts(form.cleaned_data["excel_file"])
        except Exception as exc:
            logger.exception("خطا در ورود فایل: %s", exc)
            messages.error(request, f"خطا در خواندن فایل: {exc}")
            return redirect("contacts")

        summary = (
            f"{result.imported} مخاطب جدید اضافه شد، {result.duplicates} تکراری نادیده گرفته شد"
            f" و {result.invalid} شماره نامعتبر بود."
        )
        if result.errors:
            summary += " نمونه خطاها: " + " | ".join(result.errors[:3])
        if result.imported or result.updated:
            messages.success(request, summary)
        else:
            messages.warning(request, summary)
        return redirect("contacts")


@require_POST
def add_contact(request):
    form = ContactForm(request.POST)
    if form.is_valid():
        form.save()
        messages.success(request, "مخاطب جدید با موفقیت اضافه شد.")
    else:
        errors = " ".join(error for errors in form.errors.values() for error in errors)
        messages.error(request, errors or "اطلاعات مخاطب نامعتبر است.")
    return redirect("contacts")


@require_POST
def delete_contact(request, pk):
    contact = get_object_or_404(Contact, pk=pk)
    contact.delete()
    messages.success(request, "مخاطب حذف شد.")
    return redirect(request.POST.get("next") or "contacts")


@require_POST
def clear_contacts(request):
    count, _ = Contact.objects.all().delete()
    messages.success(request, f"تمام مخاطبین حذف شدند ({count} مورد).")
    return redirect("contacts")


@require_POST
def reset_contacts(request):
    mode = request.POST.get("mode") or "failed"
    if mode == "all":
        updated = Contact.objects.all().update(status="pending", sent_at=None)
    else:
        updated = Contact.objects.filter(status__in=["failed", "invalid"]).update(status="pending")
    messages.success(request, f"وضعیت {updated} مخاطب برای ارسال مجدد بازنشانی شد.")
    return redirect("contacts")


@require_GET
def export_contacts(request):
    data = export_contacts_csv()
    response = HttpResponse(data, content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="contacts.csv"'
    return response


@require_GET
def sample_excel(request):
    response = HttpResponse(
        sample_contacts_xlsx(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="contacts_sample.xlsx"'
    return response


# ----------------------------------------------------------------------------- قالب‌های پیام
class MessageTemplatesView(ListView, FormView):
    model = MessageTemplate
    template_name = "core/messages.html"
    context_object_name = "templates"
    form_class = MessageTemplateForm
    success_url = reverse_lazy("messages")

    def get_queryset(self):
        return MessageTemplate.objects.all()

    def form_valid(self, form):
        form.save()
        messages.success(self.request, "قالب پیام جدید با موفقیت ذخیره شد.")
        return super().form_valid(form)

    def form_invalid(self, form):
        errors = " ".join(error for errors in form.errors.values() for error in errors)
        messages.error(self.request, errors or "لطفاً خطاهای فرم را برطرف کنید.")
        return redirect("messages")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["form"] = self.get_form()
        context["active_nav"] = "messages"
        return context


@require_POST
def delete_template(request, pk):
    template = get_object_or_404(MessageTemplate, pk=pk)
    template.delete()
    messages.success(request, "قالب پیام حذف شد.")
    return redirect("messages")


@require_POST
def toggle_template(request, pk):
    template = get_object_or_404(MessageTemplate, pk=pk)
    template.is_active = not template.is_active
    template.save(update_fields=["is_active", "updated_at"])
    messages.success(
        request,
        f"قالب «{template.name}» {'فعال' if template.is_active else 'غیرفعال'} شد.",
    )
    return redirect("messages")


# ----------------------------------------------------------------------------- پاسخ خودکار
class AutoRepliesView(ListView, FormView):
    model = AutoReply
    template_name = "core/autoreplies.html"
    context_object_name = "replies"
    form_class = AutoReplyForm
    success_url = reverse_lazy("autoreplies")

    def form_valid(self, form):
        form.save()
        messages.success(self.request, "پاسخ خودکار جدید با موفقیت اضافه شد.")
        return super().form_valid(form)

    def form_invalid(self, form):
        errors = " ".join(error for errors in form.errors.values() for error in errors)
        messages.error(self.request, errors or "لطفاً خطاهای فرم را برطرف کنید.")
        return redirect("autoreplies")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["form"] = self.get_form()
        context["active_nav"] = "autoreplies"
        return context


@require_POST
def delete_autoreply(request, pk):
    reply = get_object_or_404(AutoReply, pk=pk)
    reply.delete()
    messages.success(request, "پاسخ خودکار حذف شد.")
    return redirect("autoreplies")


@require_POST
def toggle_autoreply(request, pk):
    reply = get_object_or_404(AutoReply, pk=pk)
    reply.is_active = not reply.is_active
    reply.save(update_fields=["is_active", "updated_at"])
    messages.success(
        request,
        f"پاسخ «{reply.keyword}» {'فعال' if reply.is_active else 'غیرفعال'} شد.",
    )
    return redirect("autoreplies")


# ----------------------------------------------------------------------------- کمپین و آمار
@require_POST
def start_campaign(request):
    reset_stuck_campaigns()
    started, message = start_campaign_worker()
    if started:
        messages.success(request, message)
    else:
        messages.warning(request, message)
    return redirect("dashboard")


@require_POST
def stop_campaign(request):
    message = stop_campaign_worker()
    messages.info(request, message)
    return redirect("dashboard")


@require_GET
def get_stats(request):
    campaign = Campaign.get_default()
    settings_obj = Settings.get_solo()
    now = timezone.now()
    hour_ago = now - timedelta(hours=1)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    status_counts = {
        row["status"]: row["count"]
        for row in Contact.objects.values("status").annotate(count=Count("id"))
    }
    total = sum(status_counts.values())
    sent = status_counts.get("sent", 0)
    failed = status_counts.get("failed", 0)
    invalid = status_counts.get("invalid", 0)
    pending = status_counts.get("pending", 0)

    # نمودار ۷ روز اخیر
    daily_labels = []
    daily_sent = []
    daily_failed = []
    for days_ago in range(6, -1, -1):
        day = (timezone.localtime(now) - timedelta(days=days_ago)).date()
        day_logs = MessageLog.objects.filter(timestamp__date=day)
        daily_labels.append(day.strftime("%m/%d"))
        daily_sent.append(day_logs.filter(status="sent").count())
        daily_failed.append(
            day_logs.filter(status__in=["failed", "invalid"]).count()
        )

    recent_logs = list(
        MessageLog.objects.select_related("contact")[:10]
    )
    log_data = [
        {
            "time": timezone.localtime(log.timestamp).strftime("%H:%M"),
            "status": log.status,
            "contact": log.contact.name,
        }
        for log in reversed(recent_logs)
    ]

    worker_running = is_worker_running()
    campaign_running = campaign.status == "running" and worker_running

    return JsonResponse(
        {
            "total": total,
            "sent": sent,
            "failed": failed,
            "invalid": invalid,
            "pending": pending,
            "running": campaign_running,
            "campaign_status": campaign.status,
            "campaign_status_display": campaign.get_status_display(),
            "campaign_error": campaign.last_error,
            "logs": log_data,
            "daily": {
                "labels": daily_labels,
                "sent": daily_sent,
                "failed": daily_failed,
            },
            "status_counts": {
                "sent": sent,
                "failed": failed,
                "invalid": invalid,
                "pending": pending,
            },
            "quota": {
                "hour_used": MessageLog.objects.filter(status="sent", timestamp__gte=hour_ago).count(),
                "hour_limit": settings_obj.max_messages_per_hour,
                "day_used": MessageLog.objects.filter(status="sent", timestamp__gte=day_start).count(),
                "day_limit": settings_obj.max_messages_per_day,
            },
            "progress": round(sent * 100 / total) if total else 0,
        }
    )


# ----------------------------------------------------------------------------- تنظیمات
class SettingsView(FormView):
    template_name = "core/settings.html"
    form_class = SettingsForm
    success_url = reverse_lazy("settings")

    def get_initial(self):
        settings_obj = Settings.get_solo()
        return {
            field: getattr(settings_obj, field)
            for field in self.form_class.Meta.fields
        }

    def form_valid(self, form):
        settings_obj = Settings.get_solo()
        for field, value in form.cleaned_data.items():
            setattr(settings_obj, field, value)
        settings_obj.save()
        messages.success(self.request, "تنظیمات با موفقیت ذخیره شد.")
        return super().form_valid(form)

    def form_invalid(self, form):
        errors = " ".join(error for errors in form.errors.values() for error in errors)
        messages.error(self.request, errors or "لطفاً خطاهای فرم را برطرف کنید.")
        return self.render_to_response(self.get_context_data(form=form))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["active_nav"] = "settings"
        context["settings"] = Settings.get_solo()
        return context


# ----------------------------------------------------------------------------- گزارش‌ها
class LogsView(ListView):
    model = MessageLog
    template_name = "core/logs.html"
    context_object_name = "logs"
    paginate_by = 30

    def get_queryset(self):
        queryset = MessageLog.objects.select_related("contact", "account", "template")
        status = (self.request.GET.get("status") or "").strip()
        query = (self.request.GET.get("q") or "").strip()
        if status in dict(MessageLog.STATUS_CHOICES):
            queryset = queryset.filter(status=status)
        if query:
            phone_part = phone_search_digits(query)
            phone_filter = Q(contact__phone__icontains=query)
            if phone_part:
                phone_filter |= Q(contact__phone__icontains=phone_part)
            queryset = queryset.filter(
                Q(contact__name__icontains=query)
                | phone_filter
                | Q(error_message__icontains=query)
            )
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["active_nav"] = "logs"
        context["status_choices"] = MessageLog.STATUS_CHOICES
        context["status_filter"] = self.request.GET.get("status", "")
        context["query"] = self.request.GET.get("q", "")
        context["filtered_total"] = self.get_queryset().count()
        query_params = self.request.GET.copy()
        query_params.pop("page", None)
        context["querystring"] = query_params.urlencode()
        return context


@require_GET
def export_logs(request):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="message_logs.csv"'
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(["Contact", "Phone", "Status", "Account", "Template", "Time", "Error"])
    for log in MessageLog.objects.select_related("contact", "account", "template")[:5000]:
        writer.writerow(
            [
                log.contact.name,
                log.contact.phone,
                log.get_status_display(),
                log.account.name if log.account else "",
                log.template.name if log.template else "",
                timezone.localtime(log.timestamp).strftime("%Y-%m-%d %H:%M"),
                log.error_message,
            ]
        )
    return response
