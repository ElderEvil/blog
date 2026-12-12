import json
import re
import tempfile
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image as PILImage
from wagtail.images import get_image_model
from wagtail.models import Page, Site

from home.blocks import TrackBlock
from home.models import BlogPage, HomePage, Series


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


class SeriesNavigationTests(SiteFixtureMixin, TestCase):
    """Neighbours come off one ordering; assertions walk it from both ends."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.series = Series.objects.create(name="Reading", slug="reading")
        # created out of date order on purpose: sorting must not follow pk
        cls.second = cls._series_post("Part Two", "part-two", "2026-02-01")
        cls.first = cls._series_post("Part One", "part-one", "2026-01-01")
        cls.third = cls._series_post("Part Three", "part-three", "2026-03-01")

    @classmethod
    def _series_post(cls, title, slug, date):
        post = BlogPage(
            title=title,
            slug=slug,
            date=date,
            intro="One part of a run.",
            author="Nyx",
            series=cls.series,
        )
        cls.home.add_child(instance=post)
        post.save_revision().publish()
        return post

    def test_previous_and_next_follow_the_date_order(self):
        self.assertIsNone(self.first.previous_in_series)
        self.assertEqual(self.first.next_in_series.pk, self.second.pk)
        self.assertEqual(self.second.previous_in_series.pk, self.first.pk)
        self.assertEqual(self.second.next_in_series.pk, self.third.pk)
        self.assertEqual(self.third.previous_in_series.pk, self.second.pk)
        self.assertIsNone(self.third.next_in_series)

    def test_series_posts_covers_the_whole_run(self):
        self.assertEqual(
            [post.pk for post in self.first.series_posts],
            [self.first.pk, self.second.pk, self.third.pk],
        )

    def test_post_without_a_series_has_no_neighbours(self):
        self.assertIsNone(self.post.series_id)
        self.assertIsNone(self.post.previous_in_series)
        self.assertIsNone(self.post.next_in_series)
        self.assertEqual(list(self.post.series_posts), [])

    def test_page_shows_the_series_and_its_neighbours(self):
        body = self.client.get(self.second.url).content.decode()
        self.assertIn('<span class="meta__series">Reading</span>', body)
        self.assertIn('aria-label="More in this series"', body)
        self.assertIn(f'href="{self.first.url}"', body)
        self.assertIn(f'href="{self.third.url}"', body)
        self.assertIn("← Previous in series", body)
        self.assertIn("Next in series →", body)


class TableOfContentsTests(SiteFixtureMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.page = BlogPage(
            title="Three Rooms",
            slug="three-rooms",
            date="2026-02-02",
            intro="A post with a shape.",
            author="Nyx",
            body=json.dumps(
                [
                    {"type": "heading", "value": "The room", "id": "h1"},
                    {"type": "paragraph", "value": "<p>Prose.</p>", "id": "p1"},
                    {"type": "heading", "value": "A detour & return", "id": "h2"},
                    {"type": "heading", "value": "The end", "id": "h3"},
                ]
            ),
        )
        cls.home.add_child(instance=cls.page)
        cls.page.save_revision().publish()

    def test_toc_lists_headings_in_document_order(self):
        self.assertEqual(
            self.page.toc,
            [
                {"slug": "the-room", "text": "The room"},
                {"slug": "a-detour-return", "text": "A detour & return"},
                {"slug": "the-end", "text": "The end"},
            ],
        )

    def test_toc_slugs_are_the_ids_the_heading_block_renders(self):
        """The nav is useless if it links to ids the heading template never emits."""
        body = self.client.get(self.page.url).content.decode()
        for entry in self.page.toc:
            self.assertIn(f'id="{entry["slug"]}"', body)

    def test_toc_nav_renders_with_three_or_more_headings(self):
        body = self.client.get(self.page.url).content.decode()
        self.assertIn('<nav class="toc" aria-label="On this page">', body)
        self.assertIn('href="#the-room"', body)


class RichBlockTests(SiteFixtureMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.page = BlogPage(
            title="Quotes and Warnings",
            slug="quotes-and-warnings",
            date="2026-02-03",
            intro="Two new blocks.",
            author="Nyx",
            body=json.dumps(
                [
                    {
                        "type": "quote",
                        "value": {"quote": "Vaults breathe.", "attribution": "Nyx"},
                        "id": "q1",
                    },
                    {"type": "callout", "value": "<p>Mind the seals.</p>", "id": "c1"},
                ]
            ),
        )
        cls.home.add_child(instance=cls.page)
        cls.page.save_revision().publish()

    def test_quote_and_callout_render_their_templates(self):
        body = self.client.get(self.page.url).content.decode()
        self.assertIn('<blockquote class="quote">', body)
        self.assertIn("Vaults breathe.", body)
        self.assertIn('<cite class="quote__cite">Nyx</cite>', body)
        self.assertIn('<aside class="callout">', body)
        self.assertIn("Mind the seals.", body)


class StructuredImageTests(SiteFixtureMixin, TestCase):
    """The Share card and the structured data must describe the same crop."""

    @classmethod
    def setUpClass(cls):
        cls.media_root = tempfile.TemporaryDirectory()
        cls.storage_override = override_settings(
            MEDIA_ROOT=cls.media_root.name,
            MEDIA_URL="/media/",
            STORAGES={
                "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
            },
        )
        cls.storage_override.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls.storage_override.disable()
        cls.media_root.cleanup()

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        buffer = BytesIO()
        PILImage.new("RGB", (1600, 900), "black").save(buffer, format="PNG")
        image = get_image_model()(title="Lead")
        image.file.save(
            "lead.png",
            SimpleUploadedFile("lead.png", buffer.getvalue(), content_type="image/png"),
            save=True,
        )
        cls.image = image
        cls.page = BlogPage(
            title="With a Lead Image",
            slug="with-a-lead-image",
            date="2026-02-04",
            intro="One picture.",
            author="Nyx",
            body=json.dumps(
                [
                    {"type": "image", "value": image.pk, "id": "i1"},
                    {"type": "paragraph", "value": "<p>After the picture.</p>", "id": "p1"},
                ]
            ),
        )
        cls.home.add_child(instance=cls.page)
        cls.page.save_revision().publish()

    def test_json_ld_image_is_the_fill_rendition(self):
        article = self.page.json_ld["@graph"][0]
        expected = self.image.get_rendition("fill-1200x630").full_url
        self.assertEqual(article["image"], expected)
        self.assertIn("fill-1200x630", article["image"])
        body_image = self.page.specific.og_image
        self.assertEqual(article["image"], body_image.get_rendition("fill-1200x630").full_url)

    def test_landscape_image_is_not_capped_as_portrait(self):
        html = self.client.get(self.page.url).content.decode()
        self.assertNotIn("figure--portrait", html)

    def test_image_without_a_description_shows_no_caption(self):
        """the image's title is an upload label ("lead.png"), not prose; it
        used to be printed under every picture."""
        html = self.client.get(self.page.url).content.decode()
        self.assertNotIn("<figcaption>", html)

    def test_description_becomes_alt_text_and_caption(self):
        description = "A phone home screen with only de-Googled apps."
        self.image.description = description
        self.image.save()

        html = self.client.get(self.page.url).content.decode()
        self.assertIn(f'alt="{description}"', html)
        self.assertIn(f"<figcaption>{description}</figcaption>", html)

    def test_portrait_image_is_marked_for_the_height_cap(self):
        """A phone screenshot at 2:1 would otherwise span two viewports on
        desktop; the class lets the stylesheet cap its height."""
        buffer = BytesIO()
        PILImage.new("RGB", (600, 1400), "black").save(buffer, format="PNG")
        tall = get_image_model()(title="Phone")
        tall.file.save(
            "phone.png",
            SimpleUploadedFile("phone.png", buffer.getvalue(), content_type="image/png"),
            save=True,
        )
        page = BlogPage(
            title="Phone Screenshot",
            slug="phone-screenshot",
            date="2026-02-05",
            intro="One tall picture.",
            author="Nyx",
            body=json.dumps([{"type": "image", "value": tall.pk, "id": "t1"}]),
        )
        self.home.add_child(instance=page)
        page.save_revision().publish()

        html = self.client.get(page.url).content.decode()
        self.assertIn('class="figure--portrait"', html)


class TrackBlockTests(TestCase):
    """a track must never render a player it cannot play."""

    def render(self, **kwargs):
        block = TrackBlock()
        return block.render(block.to_python(kwargs))

    def test_audio_url_renders_a_player(self):
        html = self.render(
            number="I",
            title="The First Spark",
            duration="4:51",
            audio_url="https://media.evillab.tech/first-spark.mp3",
            listen_url="https://www.youtube.com/watch?v=rL60M3mvTDs",
        )
        self.assertIn("<audio", html)
        self.assertIn("https://media.evillab.tech/first-spark.mp3", html)
        self.assertIn("track--playable", html)

    def test_without_audio_it_degrades_to_a_link(self):
        html = self.render(
            number="II",
            title="Together Bound",
            duration="5:27",
            listen_url="https://www.youtube.com/watch?v=-X_XbPeAVVE",
            listen_label="Listen on YouTube",
        )
        self.assertNotIn("<audio", html)
        self.assertIn("https://www.youtube.com/watch?v=-X_XbPeAVVE", html)
        self.assertIn("Listen on YouTube", html)

    def test_duration_is_printed_when_known(self):
        html = self.render(number="III", title="Feed the Beast", duration="4:20")
        self.assertIn("4:20", html)


BROWSER = "Mozilla/5.0 (X11; Linux x86_64; rv:141.0) Gecko/20100101 Firefox/141.0"
GOOGLEBOT = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"


class ViewCounterTests(SiteFixtureMixin, TestCase):
    """A view is a reader reading: not the editor, not a crawler, not a refresh."""

    def stored_count(self):
        return BlogPage.objects.get(pk=self.post.pk).view_count

    def visit(self, client=None, **headers):
        client = client or self.client
        headers.setdefault("HTTP_USER_AGENT", BROWSER)
        return client.get(self.post.url, **headers)

    def test_a_reader_counts_once(self):
        response = self.visit()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.stored_count(), 1)
        self.assertIn("1 view</span>", response.content.decode())

    def test_reloading_does_not_count_again(self):
        self.visit()
        self.visit()
        self.assertEqual(self.stored_count(), 1)

    def test_a_different_reader_counts(self):
        self.visit()
        self.visit(client=Client())
        self.assertEqual(self.stored_count(), 2)

    def test_the_editor_does_not_count_themselves(self):
        editor = get_user_model().objects.create_user("elder", password="x", is_staff=True)
        self.client.force_login(editor)
        self.visit()
        self.assertEqual(self.stored_count(), 0)

    def test_crawlers_are_not_readers(self):
        self.visit(HTTP_USER_AGENT=GOOGLEBOT)
        self.assertEqual(self.stored_count(), 0)

    def test_head_requests_do_not_count(self):
        self.client.head(self.post.url, HTTP_USER_AGENT=BROWSER)
        self.assertEqual(self.stored_count(), 0)

    def test_previews_do_not_count(self):
        self.client.get(f"{self.post.url}?preview=1", HTTP_USER_AGENT=BROWSER)
        self.assertEqual(self.stored_count(), 0)

    def test_the_count_is_hidden_until_there_is_one(self):
        # served to a crawler, so nothing was counted and the meta row omits it
        body = self.visit(HTTP_USER_AGENT=GOOGLEBOT).content.decode()
        self.assertNotIn("meta__views", body)
