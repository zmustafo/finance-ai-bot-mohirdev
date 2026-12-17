"""GET /health: 200 и версия выпуска из файла VERSION (AGENTS.md, фаза 5) — после деплоя видно, какой код работает."""
from pathlib import Path

import pytest

VERSION_FILE = Path(__file__).resolve().parents[1] / "VERSION"


@pytest.mark.anyio
async def test_health_returns_ok_and_version_from_file(make_client):
    """После деплоя по ответу видно, какой выпуск работает: версия — из файла VERSION, а не вписана в код."""
    async with make_client() as client:
        response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": VERSION_FILE.read_text(encoding="utf-8").strip()}
