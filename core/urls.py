from django.urls import path

from . import views

urlpatterns = [
    path("", views.DashboardView.as_view(), name="dashboard"),
    path("accounts/", views.AccountsView.as_view(), name="accounts"),
    path("accounts/connect/<int:pk>/", views.connect_account, name="connect_account"),
    path("accounts/qr/<int:pk>/", views.get_qr, name="get_qr"),
    path("accounts/disconnect/<int:pk>/", views.disconnect_account, name="disconnect_account"),
    path("accounts/delete/<int:pk>/", views.delete_account, name="delete_account"),
    path("accounts/toggle/<int:pk>/", views.toggle_account_active, name="toggle_account_active"),
    path("campaign/start/", views.start_campaign, name="start_campaign"),
    path("campaign/stop/", views.stop_campaign, name="stop_campaign"),
    path("campaign/stats/", views.get_stats, name="get_stats"),
    path("contacts/", views.ContactsView.as_view(), name="contacts"),
    path("contacts/add/", views.add_contact, name="add_contact"),
    path("contacts/delete/<int:pk>/", views.delete_contact, name="delete_contact"),
    path("contacts/clear/", views.clear_contacts, name="clear_contacts"),
    path("contacts/reset/", views.reset_contacts, name="reset_contacts"),
    path("contacts/export/", views.export_contacts, name="export_contacts"),
    path("contacts/sample/", views.sample_excel, name="sample_excel"),
    path("messages/", views.MessageTemplatesView.as_view(), name="messages"),
    path("messages/delete/<int:pk>/", views.delete_template, name="delete_template"),
    path("messages/toggle/<int:pk>/", views.toggle_template, name="toggle_template"),
    path("autoreplies/", views.AutoRepliesView.as_view(), name="autoreplies"),
    path("autoreplies/delete/<int:pk>/", views.delete_autoreply, name="delete_autoreply"),
    path("autoreplies/toggle/<int:pk>/", views.toggle_autoreply, name="toggle_autoreply"),
    path("settings/", views.SettingsView.as_view(), name="settings"),
    path("logs/", views.LogsView.as_view(), name="logs"),
    path("logs/export/", views.export_logs, name="export_logs"),
]
