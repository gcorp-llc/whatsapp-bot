from django import forms
from .models import MessageTemplate, AutoReply

class ExcelImportForm(forms.Form):
    excel_file = forms.FileField(label="فایل اکسل")

class MessageTemplateForm(forms.ModelForm):
    class Meta:
        model = MessageTemplate
        fields = ['name', 'content', 'image']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'w-full p-2 border rounded'}),
            'content': forms.Textarea(attrs={'class': 'w-full p-2 border rounded', 'rows': 5}),
            'image': forms.FileInput(attrs={'class': 'w-full p-2 border rounded'}),
        }

class AutoReplyForm(forms.ModelForm):
    class Meta:
        model = AutoReply
        fields = ['keyword', 'response', 'is_active']
        widgets = {
            'keyword': forms.TextInput(attrs={'class': 'w-full p-2 border rounded'}),
            'response': forms.Textarea(attrs={'class': 'w-full p-2 border rounded', 'rows': 3}),
        }
