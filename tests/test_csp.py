import pytest
from wagtail.models import Page, Site

from home.models import HomePage

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    ("path", "status"),
    [("/", 200), ("/missing/", 404), ("/api/v3/openapi.json", 200), ("/django-admin/login/", 200)],
)
def test_public_policy(client, settings, path, status):
    if path == "/":
        home = Page.get_first_root_node().add_child(instance=HomePage(title="Home"))
        Site.objects.update(root_page=home)
    response = client.get(path)
    assert response.status_code == status
    policy = response["Content-Security-Policy"]
    for directive in (
        f"img-src 'self' {settings.MEDIA_URL}",
        f"media-src 'self' {settings.MEDIA_URL}",
        "default-src 'self'",
        "frame-ancestors 'none'",
        "base-uri 'self'",
        "object-src 'none'",
        "form-action 'self'",
        "script-src 'self' https://analytics.evillab.tech/umami.js",
        "connect-src 'self' https://analytics.evillab.tech/api/collect",
    ):
        assert directive in policy.split("; ")
    assert "unsafe-" not in policy
    assert response["X-Frame-Options"] == "DENY"
    assert "X-Content-Type-Options" not in response
    assert "Referrer-Policy" not in response


def test_admin_allows_same_origin_preview(client):
    response = client.get("/admin/login/")
    assert response.status_code == 200
    policy = response["Content-Security-Policy"]
    assert "frame-ancestors 'self'" in policy
    assert "unsafe-eval" not in policy
    assert "script-src-elem 'self' 'unsafe-inline'" in policy


def test_docs_use_local_swagger_and_embedded_icons(client):
    response = client.get("/api/v3/docs/")
    assert response.status_code == 200
    assert b"/static/ninja/swagger-ui-bundle.js" in response.content
    assert "img-src 'self' data:" in response["Content-Security-Policy"]
    assert "unsafe-" not in response["Content-Security-Policy"]


def test_preview_keeps_public_script_policy_through_inner_middleware():
    home = Page.get_first_root_node().add_child(instance=HomePage(title="Home"))
    Site.objects.update(root_page=home)
    response = home.make_preview_request()
    policy = response["Content-Security-Policy"]
    assert "frame-ancestors 'self'" in policy
    assert "unsafe-" not in policy
