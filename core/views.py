from django.views.generic import TemplateView, ListView, FormView
from django.shortcuts import render, redirect
from django.contrib import messages
from django.urls import reverse_lazy
import pandas as pd
from .models import Contact, WhatsAppAccount, MessageTemplate, MessageLog, Settings
from .forms import ExcelImportForm, MessageTemplateForm
from .utils import WhatsAppBot
from django.http import JsonResponse
from django.db import connection

ACTIVE_BOTS = {}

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
    if account.pk not in ACTIVE_BOTS:
        bot = WhatsAppBot(account.session_path)
        bot.setup_driver()
        ACTIVE_BOTS[account.pk] = bot
        account.status = 'scanning'
        account.save()
    return JsonResponse({"status": "starting"})

def get_qr(request, pk):
    bot = ACTIVE_BOTS.get(int(pk))
    if bot:
        qr_data = bot.get_qr_code()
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

CAMPAIGN_RUNNING = False

def run_campaign():
    global CAMPAIGN_RUNNING
    CAMPAIGN_RUNNING = True

    contacts = Contact.objects.filter(status='pending')
    accounts = WhatsAppAccount.objects.filter(status='connected')
    templates = MessageTemplate.objects.all()
    settings = Settings.objects.first() or Settings.objects.create()

    if not accounts.exists() or not templates.exists():
        CAMPAIGN_RUNNING = False
        return

    account_bots = []
    for acc in accounts:
        if acc.pk in ACTIVE_BOTS:
            account_bots.append((acc, ACTIVE_BOTS[acc.pk]))

    if not account_bots:
        CAMPAIGN_RUNNING = False
        return

    sent_count = 0
    for contact in contacts:
        if not CAMPAIGN_RUNNING:
            break

        # Check working hours
        current_hour = pd.Timestamp.now().hour
        if not (settings.working_hours_start <= current_hour < settings.working_hours_end):
            # Wait 10 minutes and check again
            time.sleep(600)
            continue

        # Randomly select a bot/account
        # Re-check active bots to ensure they are still connected
        account_bots = []
        for acc in accounts:
            if acc.pk in ACTIVE_BOTS:
                account_bots.append((acc, ACTIVE_BOTS[acc.pk]))

        if not account_bots:
            CAMPAIGN_RUNNING = False
            break

        acc, bot = random.choice(account_bots)

        # Randomly select a template
        template = random.choice(templates)
        message = template.content.format(name=contact.name)

        # Send
        status = bot.send_message(contact.phone, message)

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

            # Anti-block delays
            if sent_count % settings.batch_size == 0:
                time.sleep(random.randint(settings.long_break_min, settings.long_break_max))
            else:
                time.sleep(random.randint(settings.min_delay, settings.max_delay))
        elif status == "INVALID":
            contact.status = 'invalid'
            contact.save()
        else:
            contact.status = 'failed'
            contact.save()
            MessageLog.objects.create(
                contact=contact,
                account=acc,
                template=template,
                status='failed'
            )
            time.sleep(30) # Wait a bit on failure

    CAMPAIGN_RUNNING = False
    connection.close()

def start_campaign(request):
    global CAMPAIGN_RUNNING
    if not CAMPAIGN_RUNNING:
        threading.Thread(target=run_campaign).start()
        messages.success(request, "کمپین شروع شد.")
    return redirect("dashboard")

def stop_campaign(request):
    global CAMPAIGN_RUNNING
    CAMPAIGN_RUNNING = False
    messages.info(request, "کمپین متوقف شد.")
    return redirect("dashboard")

def get_stats(request):
    total = Contact.objects.count()
    sent = Contact.objects.filter(status='sent').count()
    failed = Contact.objects.filter(status='failed').count()
    pending = Contact.objects.filter(status='pending').count()

    # Get last 10 logs for progress chart
    logs = MessageLog.objects.order_by('-timestamp')[:10]
    log_data = [{"time": l.timestamp.strftime("%H:%M"), "status": l.status} for l in reversed(logs)]

    return JsonResponse({
        "total": total,
        "sent": sent,
        "failed": failed,
        "pending": pending,
        "running": CAMPAIGN_RUNNING,
        "logs": log_data
    })

def disconnect_account(request, pk):
    bot = ACTIVE_BOTS.pop(int(pk), None)
    if bot:
        bot.close()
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
