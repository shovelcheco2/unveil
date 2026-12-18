from unveil.providers.image import ImageProvider


def default_providers():
    return [ImageProvider()]


def pick(providers, info):
    return next((p for p in providers if p.can_handle(info)), None)
