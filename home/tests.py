import json
import re
from pathlib import Path

from django.conf import settings
from django.test import TestCase
from django.urls import reverse
from wagtail.models import Page, Site

from home.models import BlogPage, HomePage


class SiteFixtureMixin:
    @classmethod
    def setUpTestData(cls):
        root = Page.get_first_root_node()
        cls.home = HomePage(title="Home", slug="test-home", intro="<p>Notes from a vault.</p>")
        root.add_child(instance=cls.home)
        cls.home.save_revision().publish()

        site = Site.objects.get(is_default_site=True)
        site.root_page = cls.home
        site.site_name = "Elder.Evil"
        site.save()

        cls.post = BlogPage(
            title="A Post About Vaults",
            slug="a-post-about-vaults",
            date="2026-01-15",
            intro="A short introduction.",
            author="Nyx",
            search_description="How one vault learned to breathe.",
            body=json.dumps(
                [
                    {"type": "heading", "value": "The room", "id": "aaa"},
                    {
                        "type": "paragraph",
                        "value": "<p>Some measured prose about the machinery.</p>",
                        "id": "bbb",
                    },
                    {"type": "code", "value": "print('hello')", "id": "ccc"},
                ]
            ),
        )
        cls.home.add_child(instance=cls.post)
        cls.post.save_revision().publish()


class DiscoveryTests(SiteFixtureMixin, TestCase):
    """Crawlers and feed readers are the readers nobody watches. Test them."""

    def test_sitemap_lists_the_post(self):
        response = self.client.get("/sitemap.xml")
        self.assertEqual(response.status_code, 200)
        body = response.content.decode()
        self.assertIn(self.post.url, body)
        self.assertIn("<lastmod>", body)

    def test_robots_points_at_the_sitemap_and_hides_the_admin(self):
        response = self.client.get("/robots.txt")
        self.assertEqual(response.status_code, 200)
        body = response.content.decode()
        self.assertIn("Sitemap: http://testserver/sitemap.xml", body)
        self.assertIn("Disallow: /admin/", body)
        self.assertIn("Disallow: /mcp/", body)

    def test_feed_renders_the_post(self):
        response = self.client.get(reverse("blog_feed"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("application/atom+xml", response["Content-Type"])
        body = response.content.decode()
        self.assertIn("A Post About Vaults", body)
        self.assertIn("A short introduction.", body)

    def test_healthz_answers(self):
        self.assertEqual(self.client.get("/healthz").content, b"ok")


class HeadMetaTests(SiteFixtureMixin, TestCase):
    def test_post_page_carries_social_and_structured_metadata(self):
        response = self.client.get(self.post.url)
        self.assertEqual(response.status_code, 200)
        body = response.content.decode()
        self.assertIn('<meta property="og:type" content="article">', body)
        self.assertIn('<meta property="og:title" content="A Post About Vaults">', body)
        self.assertIn(self.post.full_url, body)
        self.assertIn('"@type": "BlogPosting"', body)
        self.assertIn('"@type": "BreadcrumbList"', body)

    def test_description_falls_back_to_the_promote_field(self):
        body = self.client.get(self.post.url).content.decode()
        self.assertIn('content="How one vault learned to breathe."', body)

    def test_reading_time_and_headings_render(self):
        body = self.client.get(self.post.url).content.decode()
        self.assertIn("min</span>", body)
        self.assertIn('id="the-room"', body)

    def test_static_stylesheet_is_not_inlined(self):
        body = self.client.get(self.post.url).content.decode()
        self.assertIn("css/main.css", body)
        self.assertNotIn("<style>", body)

    def test_stylesheet_has_no_bare_element_selectors(self):
        """A bare `header` rule styled the masthead until a second <header> and
        header links inherited it: the article header became a flex row with the
        title squeezed into a column, and SEARCH/FEED grew to 1.2rem. Element
        selectors must stay scoped to the component classes that own them."""
        css = (Path(settings.BASE_DIR) / "blog_site/static/css/main.css").read_text()
        for element in ("header", "article", "nav", "footer", "main"):
            self.assertIsNone(
                re.search(rf"^{element}\s*(,[^{{]*)?\{{", css, re.MULTILINE),
                f"bare `{element}` selector leaks onto unrelated markup; scope it to a class",
            )
        self.assertIn(".masthead {", css)
        self.assertIn(".article__header {", css)
