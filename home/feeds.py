from datetime import datetime, time, timezone

from django.conf import settings
from django.contrib.syndication.views import Feed
from django.utils.feedgenerator import Atom1Feed

from home.models import BlogPage


class LatestPostsFeed(Feed):
    """Atom feed over the live blog.

    Wagtail ships no feed of its own, so this is Django's syndication framework.
    The route must precede the Wagtail catch-all in urls.py or /feed/ 404s.
    """

    feed_type = Atom1Feed

    @property
    def title(self):
        return settings.WAGTAIL_SITE_NAME

    @property
    def description(self):
        return getattr(settings, "SITE_DESCRIPTION", "Notes from a self-hosted vault.")

    @property
    def link(self):
        return "/"

    def items(self):
        return BlogPage.objects.live().public().order_by("-date")[:20]

    def item_title(self, item):
        return item.title

    def item_description(self, item):
        return item.intro

    def item_link(self, item):
        return item.full_url

    def item_author_name(self, item):
        return item.author

    def item_pubdate(self, item):
        # BlogPage.date is a DateField; syndication needs an aware datetime.
        return datetime.combine(item.date, time(9, 0), tzinfo=timezone.utc)
