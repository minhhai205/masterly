"""Anyone in a group may see its models by name, and nothing more about them."""

from __future__ import annotations

from masterly.multi_user.context import current_user_for, reset_current_user, set_current_user
from masterly.services.config import get_model_catalog_service
from tests.api.test_chat_ws import _login, client  # noqa: F401
from tests.conftest import new_learner, new_owner

URL = "/api/v1/models"


def test_owner_and_learner_see_the_groups_models_without_secrets(client):  # noqa: F811
    owner = new_owner()
    token = set_current_user(current_user_for(owner))
    try:
        service = get_model_catalog_service()
        catalog = service.load()
        catalog["services"]["llm"] = {
            "active_profile_id": "p",
            "active_model_id": "m1",
            "profiles": [
                {
                    "id": "p",
                    "name": "Gateway",
                    "binding": "openai",
                    "base_url": "https://secret.example.com/v1",
                    "api_key": "sk-hidden",
                    "models": [
                        {"id": "m1", "name": "One", "model": "gpt-one", "context_window": "128000"},
                        {"id": "m2", "name": "Two", "model": "gpt-two"},
                    ],
                }
            ],
        }
        service.save(catalog)
    finally:
        reset_current_user(token)

    for account, password in ((owner, "owner-pass"), (new_learner(owner.group_id), "learner-pass")):
        _login(client, account, password)
        response = client.get(URL)
        models = response.json()["models"]
        assert [(m["model_name"], m["default"]) for m in models] == [("One", True), ("Two", False)]
        assert models[0]["context_window"] == 128000
        assert "sk-hidden" not in response.text and "secret.example.com" not in response.text

    _login(client, new_owner())
    assert all(m["model_name"] not in {"One", "Two"} for m in client.get(URL).json()["models"])
    client.cookies.clear()
    assert client.get(URL).status_code == 401
