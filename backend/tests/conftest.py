"""Shared pytest fixtures using isolated in-memory SQLite DB."""

import os
import pytest
from fastapi.testclient import TestClient

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["JWT_SECRET"] = "test-jwt-secret-32-chars-minimum-ok"
os.environ["DEVICE_TOKEN_SIGNING_SECRET"] = "test-device-secret-32-chars-ok"
os.environ["AI_PROVIDER"] = "gemini"
os.environ["GEMINI_API_KEY"] = ""
os.environ["GROQ_API_KEY"] = ""

from app.core.config import Settings
from app.db.client import reset_db_client
from app.main import create_app


@pytest.fixture()
def test_settings() -> Settings:
    return Settings(
        APP_ENV="test",
        DATABASE_URL="sqlite:///:memory:",
        JWT_SECRET="test-jwt-secret-32-chars-minimum-ok",
        DEVICE_TOKEN_SIGNING_SECRET="test-device-secret-32-chars-ok",
        CORS_ALLOWED_ORIGINS="http://localhost:5173",
    )


@pytest.fixture()
def client(test_settings: Settings) -> TestClient:
    reset_db_client(test_settings)
    app = create_app()
    return TestClient(app)
