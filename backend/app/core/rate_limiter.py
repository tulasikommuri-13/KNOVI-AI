from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import get_settings


def _get_limiter() -> Limiter:
    settings = get_settings()
    return Limiter(
        key_func=get_remote_address,
        default_limits=[settings.RATE_LIMIT_DEFAULT] if settings.RATE_LIMIT_ENABLED else [],
        enabled=settings.RATE_LIMIT_ENABLED,
    )


limiter = _get_limiter()
