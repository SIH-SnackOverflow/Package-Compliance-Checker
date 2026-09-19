"""
QR code / short link for a scan's public, no-login verification page (see
app/api/public.py). Encodes settings.PUBLIC_BASE_URL + "/verify/<token>" —
a FRONTEND route, not this API directly, so scanning it opens a formatted
page rather than raw JSON.

PUBLIC_BASE_URL defaults to localhost, which won't resolve from a phone on
a live demo — see the setting's docstring in app/core/config.py for how to
point it at the machine's LAN IP before demoing this feature.
"""
from pathlib import Path

import qrcode

from app.core.config import settings

_QR_DIR = settings.REPORTS_DIR.parent / "qrcodes"


def verification_url(token: str) -> str:
    return f"{settings.PUBLIC_BASE_URL.rstrip('/')}/verify/{token}"


def get_or_create_qr(token: str) -> str:
    """Returns the filesystem path to a PNG QR code for this token, generating it once and caching on disk."""
    _QR_DIR.mkdir(parents=True, exist_ok=True)
    path = _QR_DIR / f"{token}.png"
    if not path.exists():
        img = qrcode.make(verification_url(token))
        img.save(str(path))
    return str(path)
