from unveil.providers.archive import ArchiveProvider
from unveil.providers.folder import FolderProvider
from unveil.providers.font import FontProvider
from unveil.providers.image import ImageProvider
from unveil.providers.media import MediaProvider
from unveil.providers.office import OfficeProvider
from unveil.providers.pdf import PdfProvider
from unveil.providers.text import TextProvider


def default_providers():
    # Order matters: SVG is also text/plain, so images come before text.
    return [FolderProvider(), ImageProvider(), PdfProvider(), MediaProvider(),
            FontProvider(), OfficeProvider(), ArchiveProvider(), TextProvider()]


def pick(providers, info):
    return next((p for p in providers if p.can_handle(info)), None)
