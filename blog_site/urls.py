from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.decorators.csp import csp_override
from django.views.generic.base import RedirectView
from rest_framework.routers import DefaultRouter
from wagtail import urls as wagtail_urls
from wagtail.admin import urls as wagtailadmin_urls
from wagtail.api.v2.router import WagtailAPIRouter
from wagtail.api.v2.views import PagesAPIViewSet
from wagtail.api.v3.urls import api as api_v3
from wagtail.contrib.sitemaps.views import sitemap
from wagtail.documents import urls as wagtaildocs_urls
from wagtail.images.api.v2.views import ImagesAPIViewSet
from wagtail.utils.urlpatterns import decorate_urlpatterns

from home.api import BlogPageAPIViewSet
from home.feeds import LatestPostsFeed
from home.image_api import ImageUploadView
from home.views import healthz, robots_txt
from search.views import search

# Wagtail read-only API (pages, images)
wagtail_api_router = WagtailAPIRouter("wagtailapi")
wagtail_api_router.register_endpoint("pages", PagesAPIViewSet)
wagtail_api_router.register_endpoint("images", ImagesAPIViewSet)

# DRF router for write endpoints (blog CRUD)
drf_router = DefaultRouter()
drf_router.register(r"blog", BlogPageAPIViewSet, basename="blog")

decorate_urlpatterns(wagtailadmin_urls.urlpatterns, csp_override(settings.WAGTAIL_CSP))

# Keep Ninja's WAGTAILAPI_DOCS_ENABLED gate and the JSON schema policy intact.
v3_urls = api_v3.urls
for pattern in v3_urls[0]:
    if getattr(pattern, "name", None) == "openapi-view":
        pattern.callback = csp_override(settings.DOCS_CSP)(pattern.callback)

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("admin/", include(wagtailadmin_urls)),
    path("documents/", include(wagtaildocs_urls)),
    path("search/", search, name="search"),
    path("sitemap.xml", sitemap, name="sitemap"),
    path("robots.txt", robots_txt, name="robots"),
    path("feed/", LatestPostsFeed(), name="blog_feed"),
    path("healthz", healthz, name="healthz"),
    path(
        "favicon.ico",
        RedirectView.as_view(url=f"{settings.STATIC_URL}favicon.svg", permanent=True),
    ),
    path(
        "api/v2/",
        include((wagtail_api_router.get_urlpatterns(), "wagtailapi"), namespace="wagtailapi"),
    ),
    # v3 is the canonical write API. wagtail-mcp assumes this exact prefix, which is
    # why the published-at /api/v3-preview/ path is now a redirect rather than a mount.
    path("api/v3/", v3_urls),
    path(
        "api/v3-preview/<path:rest>",
        RedirectView.as_view(url="/api/v3/%(rest)s", permanent=False),
    ),
    # MCP endpoint: bearer-token authenticated, in-process dispatch over the v3 API.
    path("mcp/", include("wagtail_mcp.urls")),
    path("api/", include(drf_router.urls)),
    path("api/images/", ImageUploadView.as_view(), name="image-upload"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

urlpatterns += [
    path("", include(wagtail_urls)),
]
