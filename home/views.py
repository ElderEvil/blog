from django.db import connection
from django.http import HttpResponse
from django.views.decorators.cache import cache_page


@cache_page(60 * 30)
def robots_txt(request):
    """Crawl policy. The sitemap line must be absolute, and the admin and write APIs
    must stay out of the index even though they answer on the same host."""
    lines = [
        "User-agent: *",
        "Allow: /",
        "Disallow: /admin/",
        "Disallow: /django-admin/",
        "Disallow: /api/",
        "Disallow: /mcp/",
        "Disallow: /search/",
        "",
        f"Sitemap: {request.build_absolute_uri('/sitemap.xml')}",
        "",
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")


def healthz(request):
    """Liveness and readiness in one: the pod is useless if SQLite is not answering."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        cursor.fetchone()
    return HttpResponse("ok", content_type="text/plain; charset=utf-8")
