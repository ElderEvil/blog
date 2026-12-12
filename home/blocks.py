from wagtail import blocks
from wagtail.embeds.blocks import EmbedBlock
from wagtail.images.blocks import ImageChooserBlock


class QuoteBlock(blocks.StructBlock):
    # wagtail 8's BlockQuoteBlock is a plain TextBlock, so a quote cannot carry
    # its attribution; the struct keeps both fields for the template.
    quote = blocks.TextBlock()
    attribution = blocks.CharBlock(required=False)

    class Meta:
        icon = "openquote"
        template = "blocks/quote.html"


class TrackBlock(blocks.StructBlock):
    """One track of an album or EP.

    given a direct audio URL it renders a real <audio> player; without one it
    degrades to a link card, so a track is never a player that cannot play.
    """

    number = blocks.CharBlock(max_length=10, help_text="Roman numeral, e.g. II")
    title = blocks.CharBlock()
    duration = blocks.CharBlock(required=False, help_text="e.g. 4:51")
    audio_url = blocks.URLBlock(
        required=False,
        help_text="Direct link to an audio file (mp3/ogg/m4a). Shows an inline player.",
    )
    listen_url = blocks.URLBlock(
        required=False,
        help_text="Where to listen when there is no audio file, e.g. the YouTube watch page.",
    )
    listen_label = blocks.CharBlock(required=False, default="Listen")
    note = blocks.CharBlock(required=False, help_text="Optional line under the player")

    class Meta:
        icon = "media"
        template = "blocks/track.html"
        label = "Track"


class BodyBlock(blocks.StreamBlock):
    heading = blocks.CharBlock(
        form_classname="title",
        icon="title",
        template="blocks/heading.html",
    )
    paragraph = blocks.RichTextBlock(features=["bold", "italic", "link", "ol", "ul", "code"])
    image = ImageChooserBlock(template="blocks/image.html")
    quote = QuoteBlock()
    callout = blocks.RichTextBlock(
        icon="warning",
        template="blocks/callout.html",
        features=["bold", "italic", "link", "ol", "ul"],
    )
    embed = EmbedBlock()
    track = TrackBlock()
    code = blocks.CharBlock(
        label="Code",
        icon="code",
        template="blocks/code.html",
    )
