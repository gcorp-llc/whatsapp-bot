from django.urls import path
from . import views

urlpatterns = [
    path("", views.DashboardView.as_view(), name="dashboard"),
    path("accounts/", views.AccountsView.as_view(), name="accounts"),
    path("accounts/connect/<int:pk>/", views.connect_account, name="connect_account"),
    path("accounts/qr/<int:pk>/", views.get_qr, name="get_qr"),
    path("accounts/disconnect/<int:pk>/", views.disconnect_account, name="disconnect_account"),
    path("campaign/start/", views.start_campaign, name="start_campaign"),
    path("campaign/stop/", views.stop_campaign, name="stop_campaign"),
    path("campaign/stats/", views.get_stats, name="get_stats"),
    path("contacts/", views.ContactsView.as_view(), name="contacts"),
    path("messages/", views.MessageTemplatesView.as_view(), name="messages"),
    path('autoreplies/', views.AutoRepliesView.as_view(), name='autoreplies'),
]
