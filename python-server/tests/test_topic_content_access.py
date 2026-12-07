import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool


@pytest.fixture
def content_api(monkeypatch, tmp_path):
    # Exercise the real route, JWT dependency, and SQL joins without cloud services.
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'unused.db'}")
    monkeypatch.setenv("REDIS_HOST", "")
    from extensions import Base, get_db
    from middleware.auth_middleware import JWTAuth
    from models import Chapter, Course, Enrollment, Subject, Topic

    service_module = ModuleType("services.content_service")
    service_module.ContentService = type("ContentService", (), {})
    byok_module = ModuleType("utils.byok_helper")
    byok_module.get_required_api_key = lambda: "test-only"
    monkeypatch.setitem(sys.modules, service_module.__name__, service_module)
    monkeypatch.setitem(sys.modules, byok_module.__name__, byok_module)

    route_path = Path(__file__).resolve().parents[1] / "routes/content_routes.py"
    spec = spec_from_file_location("topic_content_routes_under_test", route_path)
    routes = module_from_spec(spec)
    spec.loader.exec_module(routes)

    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    with engine.begin() as db:
        db.execute(Course.__table__.insert(), [
            {"id": 1, "name": "Draft", "description": "", "user_id": 1, "is_published": False},
            {"id": 2, "name": "Published", "description": "", "user_id": 2, "is_published": True},
        ])
        db.execute(Subject.__table__.insert(), [
            {"id": 1, "course_id": 1, "name": "Draft subject"},
            {"id": 2, "course_id": 2, "name": "Published subject"},
        ])
        db.execute(Chapter.__table__.insert(), [
            {"id": 1, "subject_id": 1, "name": "Draft chapter"},
            {"id": 2, "subject_id": 2, "name": "Published chapter"},
        ])
        db.execute(Topic.__table__.insert(), [
            {"id": 1, "chapter_id": 1, "name": "Draft topic"},
            {"id": 2, "chapter_id": 2, "name": "Published topic"},
        ])
        db.execute(Enrollment.__table__.insert(), [
            {"user_id": 3, "course_id": 2, "status": "active"},
            {"user_id": 4, "course_id": 2, "status": "dropped"},
            {"user_id": 3, "course_id": 1, "status": "active"},
        ])

    def test_db():
        with Session(engine) as db:
            yield db

    service = Mock()
    service.get_content_by_topic_id.return_value = {"content": "Lesson", "video_url": None}
    app = FastAPI()
    app.state.limiter = routes.limiter
    app.include_router(routes.content_router, prefix="/api")
    app.dependency_overrides.update({get_db: test_db, routes.get_content_service: lambda: service})
    with TestClient(app) as client:
        yield client, service, JWTAuth
    engine.dispose()


def topic_path(course, subject, chapter, topic):
    return f"/api/courses/{course}/subjects/{subject}/chapters/{chapter}/topics/{topic}/content"


@pytest.mark.parametrize(("user", "path", "status"), [
    (None, (1, 1, 1, 1), 401),
    (1, (1, 1, 1, 1), 200),
    (3, (2, 2, 2, 2), 200),
    (3, (1, 1, 1, 1), 403),
    (4, (2, 2, 2, 2), 403),
    (5, (2, 2, 2, 2), 403),
    (1, (1, 1, 1, 2), 404),
])
def test_topic_read_requires_access_to_the_matching_path(content_api, user, path, status):
    client, service, jwt = content_api
    if user is not None:
        client.cookies.set("access_token", jwt.create_access_token({"sub": str(user)}))
    response = client.get(topic_path(*path))
    assert response.status_code == status
    if status == 200:
        assert response.headers["cache-control"] == "private, no-store"
        service.get_content_by_topic_id.assert_called_once_with(path[-1])
    else:
        service.get_content_by_topic_id.assert_not_called()


def test_empty_topic_returns_an_empty_content_response(content_api):
    client, service, jwt = content_api
    client.cookies.set("access_token", jwt.create_access_token({"sub": "1"}))
    service.get_content_by_topic_id.return_value = None
    response = client.get(topic_path(1, 1, 1, 1))
    assert response.status_code == 200
    assert response.json() == {"content": None, "video_url": None}


def test_topic_write_rejects_a_mismatched_path(content_api):
    client, service, jwt = content_api
    client.cookies.set("access_token", jwt.create_access_token({"sub": "1"}))
    response = client.put(topic_path(1, 1, 1, 2), json={"content": "Replacement"})
    assert response.status_code == 403
    service.update_content.assert_not_called()
