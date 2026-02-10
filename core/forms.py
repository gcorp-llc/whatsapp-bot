from django import forms
from .models import MessageTemplate

class ExcelImportForm(forms.Form):
    excel_file = forms.FileField(label="فایل اکسل")

class MessageTemplateForm(forms.ModelForm):
    class Meta:
        model = MessageTemplate
        fields = ['content']
        widgets = {
            'content': forms.Textarea(attrs={'class': 'w-full p-2 border rounded', 'rows': 5}),
        }
