import hmac

from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader

from app.config import Settings
from app.models.domain import Team
from app.storage.memory import MemoryStore

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

# Singletons set by main.py at startup
_settings: Settings | None = None
_store: MemoryStore | None = None


def init_auth(settings: Settings, store: MemoryStore) -> None:
    global _settings, _store
    _settings = settings
    _store = store


def get_settings() -> Settings:
    assert _settings is not None
    return _settings


def get_store() -> MemoryStore:
    assert _store is not None
    return _store


async def require_team_auth(
    api_key: str | None = Security(api_key_header),
    store: MemoryStore = Depends(get_store),
) -> Team:
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-API-Key header",
        )
    team = store.get_team_by_api_key(api_key)
    if team is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid API key",
        )
    return team


async def require_admin_auth(
    api_key: str | None = Security(api_key_header),
    settings: Settings = Depends(get_settings),
) -> bool:
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-API-Key header",
        )
    if not hmac.compare_digest(api_key, settings.admin_api_key):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid admin API key",
        )
    return True
