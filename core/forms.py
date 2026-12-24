from django import forms

from .models import AutoReply, Contact, MessageTemplate, Settings
from .phone import PhoneError, normalize_phone

INPUT_CLASS = (
    "w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-sm text-slate-800 "
    "placeholder:text-slate-400 shadow-sm outline-none transition focus:border-emerald-500 "
    "focus:ring-2 focus:ring-emerald-500/20"
)
TEXTAREA_CLASS = INPUT_CLASS + " min-h-[110px] leading-7 resize-y"
CHECKBOX_CLASS = "h-4 w-4 rounded border-slate-300 text-emerald-600 focus:ring-emerald-500"
SELECT_CLASS = INPUT_CLASS + " appearance-none"
FILE_CLASS = (
    "block w-full text-sm text-slate-600 file:mr-3 file:rounded-lg file:border-0 "
    "file:bg-emerald-50 file:px-4 file:py-2 file:text-sm file:font-medium file:text-emerald-700 "
    "hover:file:bg-emerald-100"
)


class ExcelImportForm(forms.Form):
    excel_file = forms.FileField(
        label="فایل اکسل یا CSV",
        widget=forms.FileInput(attrs={"class": FILE_CLASS, "accept": ".xlsx,.xls,.csv"}),
    )

    def clean_excel_file(self):
        file_obj = self.cleaned_data["excel_file"]
        name = (file_obj.name or "").lower()
        if not name.endswith((".xlsx", ".xls", ".csv")):
            raise forms.ValidationError("فقط فایل‌های xlsx، xls و csv پشتیبانی می‌شوند.")
        if file_obj.size > 10 * 1024 * 1024:
            raise forms.ValidationError("حجم فایل نباید بیشتر از ۱۰ مگابایت باشد.")
        return file_obj


class ContactForm(forms.ModelForm):
    class Meta:
        model = Contact
        fields = ["name", "phone"]
        widgets = {
            "name": forms.TextInput(attrs={"class": INPUT_CLASS, "placeholder": "نام و نام خانوادگی"}),
            "phone": forms.TextInput(
                attrs={"class": INPUT_CLASS, "placeholder": "09121234567", "dir": "ltr"}
            ),
        }

    def clean_phone(self):
        raw = self.cleaned_data["phone"]
        try:
            return normalize_phone(raw)
        except PhoneError as exc:
            raise forms.ValidationError(str(exc))

    def clean(self):
        cleaned = super().clean()
        phone = cleaned.get("phone")
        if phone and Contact.objects.filter(phone=phone).exists():
            self.add_error("phone", "این شماره تلفن قبلاً در مخاطبین ثبت شده است.")
        return cleaned


class MessageTemplateForm(forms.ModelForm):
    class Meta:
        model = MessageTemplate
        fields = ["name", "content", "image", "is_active"]
        widgets = {
            "name": forms.TextInput(attrs={"class": INPUT_CLASS, "placeholder": "مثلاً پیام خوش‌آمدگویی"}),
            "content": forms.Textarea(
                attrs={
                    "class": TEXTAREA_CLASS,
                    "rows": 5,
                    "placeholder": "سلام {name} عزیز،\nبه فروشگاه ما خوش آمدید...",
                }
            ),
            "image": forms.FileInput(attrs={"class": FILE_CLASS, "accept": "image/*"}),
            "is_active": forms.CheckboxInput(attrs={"class": CHECKBOX_CLASS}),
        }


class AutoReplyForm(forms.ModelForm):
    class Meta:
        model = AutoReply
        fields = ["keyword", "response", "match_type", "priority", "is_active"]
        widgets = {
            "keyword": forms.TextInput(attrs={"class": INPUT_CLASS, "placeholder": "مثلاً قیمت"}),
            "response": forms.Textarea(
                attrs={"class": TEXTAREA_CLASS, "rows": 3, "placeholder": "پاسخ خودکار..."}
            ),
            "match_type": forms.Select(attrs={"class": SELECT_CLASS}),
            "priority": forms.NumberInput(attrs={"class": INPUT_CLASS, "min": 0}),
            "is_active": forms.CheckboxInput(attrs={"class": CHECKBOX_CLASS}),
        }


class SettingsForm(forms.ModelForm):
    class Meta:
        model = Settings
        fields = [
            "min_delay",
            "max_delay",
            "max_messages_per_hour",
            "max_messages_per_day",
            "batch_size",
            "long_break_min",
            "long_break_max",
            "working_hours_start",
            "working_hours_end",
            "headless",
            "simulate_typing",
            "typing_delay_min",
            "typing_delay_max",
            "auto_reply_enabled",
            "auto_reply_cooldown",
        ]
        widgets = {
            "min_delay": forms.NumberInput(attrs={"class": INPUT_CLASS, "min": 0}),
            "max_delay": forms.NumberInput(attrs={"class": INPUT_CLASS, "min": 0}),
            "max_messages_per_hour": forms.NumberInput(attrs={"class": INPUT_CLASS, "min": 1}),
            "max_messages_per_day": forms.NumberInput(attrs={"class": INPUT_CLASS, "min": 1}),
            "batch_size": forms.NumberInput(attrs={"class": INPUT_CLASS, "min": 0}),
            "long_break_min": forms.NumberInput(attrs={"class": INPUT_CLASS, "min": 0}),
            "long_break_max": forms.NumberInput(attrs={"class": INPUT_CLASS, "min": 0}),
            "working_hours_start": forms.NumberInput(attrs={"class": INPUT_CLASS, "min": 0, "max": 23}),
            "working_hours_end": forms.NumberInput(attrs={"class": INPUT_CLASS, "min": 1, "max": 24}),
            "headless": forms.CheckboxInput(attrs={"class": CHECKBOX_CLASS}),
            "simulate_typing": forms.CheckboxInput(attrs={"class": CHECKBOX_CLASS}),
            "typing_delay_min": forms.NumberInput(attrs={"class": INPUT_CLASS, "min": 0}),
            "typing_delay_max": forms.NumberInput(attrs={"class": INPUT_CLASS, "min": 0}),
            "auto_reply_enabled": forms.CheckboxInput(attrs={"class": CHECKBOX_CLASS}),
            "auto_reply_cooldown": forms.NumberInput(attrs={"class": INPUT_CLASS, "min": 0}),
        }

    def clean(self):
        cleaned = super().clean()
        pairs = [
            ("min_delay", "max_delay", "حداقل تاخیر نباید بیشتر از حداکثر تاخیر باشد."),
            ("long_break_min", "long_break_max", "حداقل استراحت طولانی نباید بیشتر از حداکثر آن باشد."),
            ("typing_delay_min", "typing_delay_max", "حداقل تاخیر تایپ نباید بیشتر از حداکثر آن باشد."),
        ]
        for low_key, high_key, message in pairs:
            low, high = cleaned.get(low_key), cleaned.get(high_key)
            if low is not None and high is not None and low > high:
                self.add_error(high_key, message)

        start, end = cleaned.get("working_hours_start"), cleaned.get("working_hours_end")
        if start is not None and end is not None and start >= end:
            self.add_error("working_hours_end", "ساعت پایان باید بعد از ساعت شروع باشد.")

        if cleaned.get("max_messages_per_hour") and cleaned.get("max_messages_per_day"):
            if cleaned["max_messages_per_hour"] > cleaned["max_messages_per_day"]:
                self.add_error(
                    "max_messages_per_hour",
                    "حداکثر پیام در ساعت نباید از حداکثر پیام در روز بیشتر باشد.",
                )
        return cleaned
