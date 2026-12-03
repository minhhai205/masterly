"""Learning paths through the API, as the signed-in account only."""

from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

from masterly.learning import naming
from tests.conftest import new_learner, new_owner


@pytest.fixture(scope="module")
def app():
    from masterly.api.main import app as fastapi_app

    return fastapi_app


@pytest.fixture
def named(monkeypatch):
    async def name(goal, **_kwargs):
        return "Calculus" if "calculus" in goal else ""

    monkeypatch.setattr(naming, "suggest_path_name", name)
    from masterly.api.routers import learning_paths

    monkeypatch.setattr(learning_paths, "suggest_path_name", name)


def _login(client, email, password):
    assert client.post("/api/auth/login", json={"email": email, "password": password}).status_code == 200


def test_paths_need_a_session(app, needs_db):
    with TestClient(app) as client:
        assert client.get("/api/v1/learning-paths").status_code == 401


def test_create_open_rename_delete(app, needs_db, named):
    owner = new_owner()
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        made = client.post("/api/v1/learning-paths", json={"goal": "Learn calculus", "emoji": "📐"})
        assert made.status_code == 201
        path = made.json()
        assert (path["name"], path["emoji"], path["goal"]) == ("Calculus", "📐", "Learn calculus")
        assert path["map"]["counts"]["total"] == 0 and path["next"]["action"] == "complete"
        assert path["learner_profile"] is None
        assert [s["kind"] for s in path["sources"]] == ["goal"]

        unnamed = client.post("/api/v1/learning-paths", json={"goal": "Đạo hàm. Cho kỳ thi"}).json()
        assert unnamed["name"] == "Đạo hàm" and unnamed["emoji"] == "🧭"

        listed = client.get("/api/v1/learning-paths").json()["paths"]
        assert {p["id"] for p in listed} == {path["id"], unnamed["id"]}

        renamed = client.patch(f"/api/v1/learning-paths/{path['id']}", json={"name": "Giải tích"})
        assert renamed.json()["name"] == "Giải tích" and renamed.json()["revision"] == 2
        assert client.get(f"/api/v1/learning-paths/{path['id']}").json()["name"] == "Giải tích"

        assert client.delete(f"/api/v1/learning-paths/{path['id']}").json() == {"deleted": True}
        assert client.get(f"/api/v1/learning-paths/{path['id']}").status_code == 404
        assert client.delete(f"/api/v1/learning-paths/{path['id']}").status_code == 404


def test_bad_requests_are_refused(app, needs_db, named):
    owner = new_owner()
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        assert client.post("/api/v1/learning-paths", json={"goal": ""}).status_code == 422
        assert client.post("/api/v1/learning-paths", json={"goal": "   "}).status_code == 422
        assert client.post("/api/v1/learning-paths", json={"goal": "x", "extra": 1}).status_code == 422
        assert client.patch("/api/v1/learning-paths/nope", json={"name": "x"}).status_code == 404


def test_another_account_gets_not_found(app, needs_db, named):
    owner = new_owner()
    learner = new_learner(owner.group_id)
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        path_id = client.post("/api/v1/learning-paths", json={"goal": "Learn calculus"}).json()["id"]
    with TestClient(app) as client:
        _login(client, learner.email, "learner-pass")
        assert client.get(f"/api/v1/learning-paths/{path_id}").status_code == 404
        assert client.get("/api/v1/learning-paths").json() == {"paths": []}
        assert client.delete(f"/api/v1/learning-paths/{path_id}").status_code == 404


def test_an_outline_is_edited_by_hand(app, needs_db, named):
    owner = new_owner()
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        path = client.post("/api/v1/learning-paths", json={"goal": "Learn calculus"}).json()
        url = f"/api/v1/learning-paths/{path['id']}/outline"
        first = client.put(
            url,
            json={
                "revision": path["revision"],
                "modules": [{"name": "Basics", "knowledge_points": [{"name": "Limits"}]}],
            },
        ).json()
        module = first["map"]["modules"][0]
        limits = module["knowledge_points"][0]["id"]
        body = {
            "revision": first["revision"],
            "modules": [
                {
                    "id": module["id"],
                    "name": "Foundations",
                    "objective": "Explain limits",
                    "knowledge_points": [
                        {"name": "Derivatives", "type": "procedure", "prerequisite_ids": [limits]},
                        {"id": limits, "name": "Limits"},
                    ],
                }
            ],
        }
        saved = client.put(url, json=body)
        assert saved.status_code == 200
        edited = saved.json()["map"]["modules"][0]
        assert (edited["id"], edited["name"], edited["objective"]) == (
            module["id"],
            "Foundations",
            "Explain limits",
        )
        points = edited["knowledge_points"]
        assert [p["name"] for p in points] == ["Derivatives", "Limits"]
        assert points[1]["id"] == limits and points[0]["prerequisite_ids"] == [limits]

        stale = client.put(url, json=body)
        assert (stale.status_code, stale.json()["detail"]) == (409, "stale")
        body["revision"] = saved.json()["revision"]
        body["modules"][0]["knowledge_points"] = []
        refused = client.put(url, json=body)
        assert refused.status_code == 422 and "knowledge point" in refused.json()["detail"]
        assert client.put(url, json={**body, "modules": []}).status_code == 422
        assert client.put("/api/v1/learning-paths/nope/outline", json=body).status_code == 404


def test_the_review_plan_and_its_recall_target(app, needs_db, named):
    owner = new_owner()
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        path = client.post("/api/v1/learning-paths", json={"goal": "Learn calculus"}).json()
        assert path["reviews"] == [] and path["review_settings"] == {"desired_retention": 0.9}
        url = f"/api/v1/learning-paths/{path['id']}/review-settings"
        saved = client.put(url, json={"desired_retention": 0.95})
        assert saved.status_code == 200
        assert saved.json()["review_settings"] == {"desired_retention": 0.95}
        assert client.get(f"/api/v1/learning-paths/{path['id']}").json()["review_settings"] == {
            "desired_retention": 0.95
        }
        for bad in (0.5, 1.0, "x"):
            assert client.put(url, json={"desired_retention": bad}).status_code == 422
        assert client.put(
            "/api/v1/learning-paths/00000000-0000-0000-0000-000000000000/review-settings",
            json={"desired_retention": 0.9},
        ).status_code == 404


def test_one_point_in_full(app, needs_db, named):
    owner = new_owner()
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        path = client.post("/api/v1/learning-paths", json={"goal": "Learn calculus"}).json()
        url = f"/api/v1/learning-paths/{path['id']}"
        outlined = client.put(
            f"{url}/outline",
            json={
                "revision": path["revision"],
                "modules": [{"name": "Basics", "knowledge_points": [{"name": "Limits"}]}],
            },
        ).json()
        limits = outlined["map"]["modules"][0]["knowledge_points"][0]["id"]
        point = client.get(f"{url}/points/{limits}")
        assert point.status_code == 200
        body = point.json()
        assert body["revision"] == outlined["revision"]
        assert (body["point"]["name"], body["point"]["module_name"]) == ("Limits", "Basics")
        assert body["point"]["status"] == "new" and body["point"]["attempts"] == []
        assert client.get(f"{url}/points/nope").status_code == 404
        assert client.get(
            "/api/v1/learning-paths/00000000-0000-0000-0000-000000000000/points/x"
        ).status_code == 404


def test_starting_a_path_over(app, needs_db, named):
    owner = new_owner()
    with TestClient(app) as client:
        _login(client, owner.email, "owner-pass")
        path = client.post("/api/v1/learning-paths", json={"goal": "Learn calculus"}).json()
        url = f"/api/v1/learning-paths/{path['id']}"
        outlined = client.put(
            f"{url}/outline",
            json={
                "revision": path["revision"],
                "modules": [{"name": "Basics", "knowledge_points": [{"name": "Limits"}]}],
            },
        ).json()
        reset = client.post(f"{url}/reset")
        assert reset.status_code == 200
        body = reset.json()
        assert body["revision"] == outlined["revision"] + 1
        assert body["map"]["modules"][0]["knowledge_points"][0]["status"] == "new"
        assert body["reviews"] == []
        assert client.post(
            "/api/v1/learning-paths/00000000-0000-0000-0000-000000000000/reset"
        ).status_code == 404

