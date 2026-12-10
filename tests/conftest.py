"""Pytest fixtures providing an isolated test DB and FastAPI TestClient."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.config import settings
from backend.db.models import Base, User
from backend.db.session import get_db
from backend.main import app


@pytest.fixture()
def test_client(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "test_findback.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "storage_dir", upload_dir)

    engine = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)

    with TestingSession() as db:
        db.add_all(
            [
                User(
                    id="owner-1",
                    name="Maya Lin",
                    email="maya@campus.edu",
                    phone_private="+1-555-9901",
                    role="owner",
                ),
                User(
                    id="finder-1",
                    name="Sam Patel",
                    email="sam@campus.edu",
                    phone_private="+1-555-9902",
                    role="finder",
                ),
                User(
                    id="staff-1",
                    name="Elena Brooks",
                    email="staff@campus.edu",
                    phone_private="+1-555-9900",
                    role="staff",
                ),
            ]
        )
        db.commit()

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, TestingSession
    app.dependency_overrides.clear()


def make_test_image_b64(color=(40, 90, 200)) -> str:
    import base64

    img = Image.new("RGB", (200, 140), (240, 244, 248))
    d = ImageDraw.Draw(img)
    d.rectangle([30, 25, 170, 115], fill=color, outline=(15, 23, 42), width=3)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return base64.b64encode(buf.getvalue()).decode("ascii")
