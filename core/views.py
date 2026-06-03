from django.views.generic import TemplateView, ListView, FormView
from django.shortcuts import render, redirect
from django.contrib import messages
from django.urls import reverse_lazy
import pandas as pd
from .models import Contact, WhatsAppAccount, MessageTemplate, MessageLog, Settings, AutoReply
from .forms import ExcelImportForm, MessageTemplateForm, AutoReplyForm
from .utils import bot_manager
from django.http import JsonResponse
from django.db import connection

class DashboardView(TemplateView):
    template_name = "core/dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['total_contacts'] = Contact.objects.count()
        context['sent_contacts'] = Contact.objects.filter(status='sent').count()
        context['failed_contacts'] = Contact.objects.filter(status='failed').count()
        context['pending_contacts'] = Contact.objects.filter(status='pending').count()
        context['connected_accounts'] = WhatsAppAccount.objects.filter(status='connected').count()
        context['settings'] = Settings.objects.first() or Settings.objects.create()
        return context

class AccountsView(ListView):
    model = WhatsAppAccount
    template_name = "core/accounts.html"
    context_object_name = "accounts"

    def post(self, request, *args, **kwargs):
        name = request.POST.get('name')
        if name:
            session_path = name.replace(" ", "_").lower()
            WhatsAppAccount.objects.get_or_create(
                name=name,
                defaults={'session_path': session_path}
            )
            messages.success(request, f"اکانت {name} اضافه شد.")
        return redirect("accounts")

def connect_account(request, pk):
    account = WhatsAppAccount.objects.get(pk=pk)
    bot = bot_manager.get_bot(account.pk, account.session_path)
    if bot:
        account.status = 'scanning'
        account.save()
        return JsonResponse({"status": "starting"})
    return JsonResponse({"status": "error"})

def get_qr(request, pk):
    bot = bot_manager.get_bot(int(pk))
    if bot:
        # Run async in thread
        future = bot_manager.run_async(bot.get_qr_code())
        qr_data = future.result(timeout=30)

        if qr_data == "CONNECTED":
            account = WhatsAppAccount.objects.get(pk=pk)
            account.status = 'connected'
            account.save()
            return JsonResponse({"status": "connected"})
        elif qr_data == "ERROR":
            return JsonResponse({"status": "error"})
        else:
            return JsonResponse({"status": "qr", "qr": qr_data})
    return JsonResponse({"status": "not_found"})

import threading
import time
import random

def run_campaign():
    from .models import Campaign
    campaign, _ = Campaign.objects.get_or_create(name="Default Campaign")
    if campaign.status == 'running':
        return # Already running

    campaign.status = 'running'
    campaign.save()

    try:
        settings = Settings.objects.first() or Settings.objects.create()
        sent_count = 0

        while campaign.status == 'running':
            # Refresh from DB
            campaign.refresh_from_db()
            if campaign.status != 'running':
                break

            contact = Contact.objects.filter(status='pending').first()
            if not contact:
                campaign.status = 'completed'
                campaign.save()
                break

            # Check working hours
            current_hour = pd.Timestamp.now().hour
            if not (settings.working_hours_start <= current_hour < settings.working_hours_end):
                time.sleep(300) # Wait 5 mins
                continue

            # Get connected accounts
            accounts = WhatsAppAccount.objects.filter(status='connected')
            if not accounts.exists():
                campaign.status = 'paused'
                campaign.save()
                break

            acc = random.choice(accounts)
            bot = bot_manager.get_bot(acc.pk, acc.session_path)

            if not bot:
                continue

            templates = MessageTemplate.objects.all()
            if not templates.exists():
                campaign.status = 'paused'
                campaign.save()
                break

            template = random.choice(templates)
            message = template.content.replace('{name}', contact.name)
            image_path = template.image.path if template.image else None

            # Run async send in bot manager loop
            future = bot_manager.run_async(bot.send_message(contact.phone, message, image_path))
            status = future.result(timeout=120)

            if status == "SENT":
                contact.status = 'sent'
                contact.sent_at = pd.Timestamp.now()
                contact.save()
                MessageLog.objects.create(
                    contact=contact,
                    account=acc,
                    template=template,
                    status='sent'
                )
                sent_count += 1

                # Anti-block
                delay = random.randint(settings.min_delay, settings.max_delay)
                if sent_count % settings.batch_size == 0:
                    delay = random.randint(settings.long_break_min, settings.long_break_max)
                time.sleep(delay)
            elif status == "INVALID":
                contact.status = 'invalid'
                contact.save()
            else:
                contact.status = 'failed'
                contact.save()
                time.sleep(60) # Wait on failure

    except Exception as e:
        print(f"Campaign error: {e}")
        campaign.status = 'paused'
        campaign.save()
    finally:
        connection.close()

def start_campaign(request):
    from .models import Campaign
    campaign, _ = Campaign.objects.get_or_create(name="Default Campaign")
    if campaign.status != 'running':
        campaign.status = 'running'
        campaign.save()
        threading.Thread(target=run_campaign, daemon=True).start()
        messages.success(request, "کمپین شروع شد.")
    return redirect("dashboard")

def stop_campaign(request):
    from .models import Campaign
    campaign, _ = Campaign.objects.get_or_create(name="Default Campaign")
    campaign.status = 'paused'
    campaign.save()
    messages.info(request, "کمپین متوقف شد.")
    return redirect("dashboard")

def get_stats(request):
    from .models import Campaign
    total = Contact.objects.count()
    sent = Contact.objects.filter(status='sent').count()
    failed = Contact.objects.filter(status='failed').count()
    pending = Contact.objects.filter(status='pending').count()

    campaign = Campaign.objects.filter(name="Default Campaign").first()
    running = campaign.status == 'running' if campaign else False

    # Get last 10 logs for progress chart
    logs = MessageLog.objects.order_by('-timestamp')[:10]
    log_data = [{"time": l.timestamp.strftime("%H:%M"), "status": l.status} for l in reversed(logs)]

    return JsonResponse({
        "total": total,
        "sent": sent,
        "failed": failed,
        "pending": pending,
        "running": running,
        "logs": log_data
    })

def disconnect_account(request, pk):
    bot_manager.disconnect_bot(int(pk))
    account = WhatsAppAccount.objects.get(pk=pk)
    account.status = 'disconnected'
    account.save()
    return redirect("accounts")

class ContactsView(ListView, FormView):
    model = Contact
    template_name = "core/contacts.html"
    context_object_name = "contacts"
    form_class = ExcelImportForm
    success_url = reverse_lazy("contacts")

    def form_valid(self, form):
        excel_file = self.request.FILES['excel_file']
        try:
            df = pd.read_excel(excel_file)
            count = 0
            for _, row in df.iterrows():
                name = row.get('Name') or row.get('نام')
                phone = row.get('Phone Number') or row.get('شماره تلفن') or row.get('Phone')

                if name and phone:
                    # Clean phone number logic
                    phone = str(phone).strip().split('.')[0] # remove .0 if float
                    if not phone.startswith('98') and not phone.startswith('+98'):
                         if phone.startswith('0'):
                             phone = '98' + phone[1:]
                         else:
                             phone = '98' + phone

                    Contact.objects.get_or_create(
                        phone=phone,
                        defaults={'name': name}
                    )
                    count += 1
            messages.success(self.request, f"{count} مخاطب با موفقیت وارد شد.")
        except Exception as e:
            messages.error(self.request, f"خطا در خواندن فایل اکسل: {e}")

        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form'] = self.get_form()
        return context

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

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form'] = self.get_form()
        return context

class MessageTemplatesView(ListView, FormView):
    model = MessageTemplate
    template_name = "core/messages.html"
    context_object_name = "templates"
    form_class = MessageTemplateForm
    success_url = reverse_lazy("messages")

    def form_valid(self, form):
        form.save()
        messages.success(self.request, "قالب پیام جدید با موفقیت اضافه شد.")
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form'] = self.get_form()
        return context
