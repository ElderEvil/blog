from django.db import models
from django.utils.html import strip_tags
from django.utils.text import slugify
from wagtail.admin.panels import FieldPanel
from wagtail.api import APIField
from wagtail.fields import RichTextField, StreamField
from wagtail.models import Page
from wagtail.snippets.models import register_snippet

from home.blocks import BodyBlock

WORDS_PER_MINUTE = 220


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


class HomePage(Page):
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


class BlogIndexPage(Page):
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


class BlogPage(Page):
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
