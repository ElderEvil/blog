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
    code = blocks.CharBlock(
        label="Code",
        icon="code",
        template="blocks/code.html",
    )
