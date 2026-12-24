from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("core.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    try:
        from django_browser_reload import urls as browser_reload_urls

        urlpatterns += [path("__reload__/", include("django_browser_reload.urls"))]
    except ImportError:
        pass
