import re
import time

from django.conf import settings
from django.db import DatabaseError, models
from django.db.models import F
from django.utils.html import strip_tags
from django.utils.text import slugify
from django.views.decorators.csp import csp_override
from wagtail.admin.panels import FieldPanel
from wagtail.api import APIField
from wagtail.fields import RichTextField, StreamField
from wagtail.models import Page
from wagtail.snippets.models import register_snippet

from home.blocks import BodyBlock

WORDS_PER_MINUTE = 220

# A view is one reader arriving at a post. Repeat loads inside the window are the
# same reader, so they do not count again.
VIEW_WINDOW_SECONDS = 24 * 60 * 60

# Cheap and deliberately crude: it needs to catch the crawlers that actually hit
# this site, not to be a verdict on every agent string in existence.
CRAWLER_PATTERN = re.compile(
    r"bot|crawl|spider|slurp|scrape|headless|curl|wget|python-requests|httpx|monitor|uptime",
    re.IGNORECASE,
)


@register_snippet
class Series(models.Model):
    """A named run of posts; the snippet keeps the name and slug in one place."""

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class PreviewPolicyMixin:
    # Wagtail runs preview through a second middleware chain. The outer admin
    # response already has a CSP header by the time its decorator runs.
    @csp_override(settings.PREVIEW_CSP)
    def serve_preview(self, request, mode_name):
        return super().serve_preview(request, mode_name)


class HomePage(PreviewPolicyMixin, Page):
    intro = RichTextField(blank=True, features=["bold", "italic", "link"])

    content_panels = Page.content_panels + [FieldPanel("intro")]

    subpage_types = ["home.BlogPage", "home.BlogIndexPage"]
    max_count = 1

    @property
    def meta_description(self):
        return self.search_description or strip_tags(self.intro)[:160]

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        context["posts"] = BlogPage.objects.child_of(self).live().order_by("-date")
        return context


class BlogIndexPage(PreviewPolicyMixin, Page):
    intro = RichTextField(blank=True, features=["bold", "italic", "link"])

    content_panels = Page.content_panels + [FieldPanel("intro")]

    subpage_types = ["home.BlogPage"]

    @property
    def meta_description(self):
        return self.search_description or strip_tags(self.intro)[:160]

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        context["posts"] = BlogPage.objects.child_of(self).live().order_by("-date")
        return context


class BlogPage(PreviewPolicyMixin, Page):
    AUTHOR_CHOICES = [
        ("Elder.Evil", "Elder.Evil"),
        ("Nyx", "Nyx"),
    ]

    date = models.DateField("Post date")
    series = models.ForeignKey(
        "home.Series",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="posts",
    )
    intro = models.CharField(max_length=250)
    body = StreamField(BodyBlock(), blank=True, use_json_field=True)
    author = models.CharField(
        max_length=20,
        choices=AUTHOR_CHOICES,
        default="Elder.Evil",
    )
    # Denormalised on the page so a post costs no joins to list or serve it.
    view_count = models.PositiveIntegerField(default=0, editable=False)

    # Shared by Wagtail's v2 and v3 APIs. In v3 these fields also form the
    # generated create and update schemas used by Hermes.
    api_fields = [
        APIField("date", writable=True),
        APIField("intro", writable=True),
        APIField("body", writable=True),
        APIField("author", writable=True),
    ]

    content_panels = Page.content_panels + [
        FieldPanel("date"),
        FieldPanel("series"),
        FieldPanel("intro"),
        FieldPanel("body"),
        FieldPanel("author"),
    ]

    parent_page_types = ["home.HomePage", "home.BlogIndexPage"]
    subpage_types = []

    def serve(self, request, *args, **kwargs):
        self.note_view(request)
        return super().serve(request, *args, **kwargs)

    def note_view(self, request):
        """Count one view per reader per post per day.

        Nothing about the reader is stored: the session already exists, and the
        stamp lives in it under this page's id. Editors and previews are skipped
        so the author does not inflate their own numbers, and the write is
        best-effort — a counter is not worth a 500 on a working page.
        """
        if request.method != "GET":
            return
        if getattr(request, "is_preview", False) or "preview" in request.GET:
            return
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and user.is_staff:
            return
        agent = request.META.get("HTTP_USER_AGENT", "")
        if not agent or CRAWLER_PATTERN.search(agent):
            return
        session = getattr(request, "session", None)
        if session is None:
            return

        key = f"viewed:{self.pk}"
        now = time.time()
        seen = session.get(key)
        if seen is not None and now - float(seen) < VIEW_WINDOW_SECONDS:
            return
        session[key] = now

        try:
            type(self).objects.filter(pk=self.pk).update(view_count=F("view_count") + 1)
        except DatabaseError:
            return
        # the database holds the new total; the instance must not render the old one
        self.view_count = (self.view_count or 0) + 1

    @property
    def meta_description(self):
        """Promote-tab description wins; the intro is a good fallback."""
        return self.search_description or self.intro

    @property
    def reading_time(self):
        words = sum(
            len(strip_tags(str(block.value)).split())
            for block in self.body
            if block.block_type in ("paragraph", "heading")
        )
        return max(1, round(words / WORDS_PER_MINUTE))

    @property
    def series_posts(self):
        """The whole run, oldest first, so neighbours are read off one ordering."""
        if self.series_id is None:
            return BlogPage.objects.none()
        return (
            BlogPage.objects.live().public().filter(series_id=self.series_id).order_by("date", "pk")
        )

    def _series_neighbour(self, step):
        if self.series_id is None:
            return None
        posts = list(self.series_posts)
        for index, post in enumerate(posts):
            if post.pk == self.pk:
                target = index + step
                return posts[target] if 0 <= target < len(posts) else None
        return None

    @property
    def previous_in_series(self):
        return self._series_neighbour(-1)

    @property
    def next_in_series(self):
        return self._series_neighbour(1)

    @property
    def toc(self):
        """Headings in document order. Duplicate text collides on the id the
        heading template emits; a dedupe scheme here would not match it."""
        return [
            {"slug": slugify(block.value), "text": block.value}
            for block in self.body
            if block.block_type == "heading"
        ]

    @property
    def og_image(self):
        """First image in the body doubles as the share card."""
        for block in self.body:
            if block.block_type == "image":
                return block.value
        return None

    def get_sitemap_urls(self, request=None):
        urls = super().get_sitemap_urls(request)
        stamp = self.last_published_at or self.first_published_at
        if stamp:
            for entry in urls:
                entry["lastmod"] = stamp
        return urls

    @property
    def json_ld(self):
        """schema.org graph for a post: the article plus its breadcrumb trail."""
        image = self.og_image
        article = {
            "@type": "BlogPosting",
            "headline": self.title,
            "description": self.meta_description,
            "datePublished": self.date.isoformat(),
            "url": self.full_url,
            "mainEntityOfPage": {"@type": "WebPage", "@id": self.full_url},
            "author": {"@type": "Person", "name": self.author},
            "publisher": {"@type": "Organization", "name": self.get_site().site_name},
        }
        if self.last_published_at:
            article["dateModified"] = self.last_published_at.isoformat()
        if image:
            # the share card uses the same crop base.html renders, so the
            # structured data and the og:image meta never disagree
            article["image"] = image.get_rendition("fill-1200x630").full_url

        site = self.get_site()
        crumbs = [{"@type": "ListItem", "position": 1, "name": "Home", "item": site.root_url}]
        parent = self.get_parent()
        if parent and parent.specific_class is not HomePage:
            crumbs.append(
                {
                    "@type": "ListItem",
                    "position": 2,
                    "name": parent.title,
                    "item": parent.full_url,
                }
            )
        crumbs.append(
            {
                "@type": "ListItem",
                "position": len(crumbs) + 1,
                "name": self.title,
                "item": self.full_url,
            }
        )

        return {
            "@context": "https://schema.org",
            "@graph": [article, {"@type": "BreadcrumbList", "itemListElement": crumbs}],
        }
