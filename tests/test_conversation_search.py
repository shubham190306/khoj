import json

import pytest

from khoj.database.adapters import ConversationAdapters
from khoj.database.models import Conversation


def make_conversation(user, title=None, slug=None, messages=None):
    conversation_log = {"chat": [{"by": "you", "message": message} for message in messages or []]}
    return Conversation.objects.create(
        user=user,
        title=title,
        slug=slug,
        conversation_log=conversation_log,
    )


# ----------------------------------------------------------------------------------------------------
@pytest.mark.django_db(transaction=True)
def test_search_matches_title_without_snippet(default_user):
    # Arrange
    make_conversation(default_user, title="Trip to Kyoto", messages=["hello"])
    make_conversation(default_user, title="Grocery list", messages=["milk"])

    # Act
    results = ConversationAdapters.search_conversation_sessions(default_user, query="kyoto")

    # Assert
    assert len(results) == 1
    conversation, snippet = results[0]
    assert conversation.title == "Trip to Kyoto"
    assert snippet is None


# ----------------------------------------------------------------------------------------------------
@pytest.mark.django_db(transaction=True)
def test_search_matches_message_text_with_snippet(default_user):
    # Arrange
    make_conversation(
        default_user,
        title="Notes",
        messages=["We should book the train to Kyoto before Friday"],
    )

    # Act
    results = ConversationAdapters.search_conversation_sessions(default_user, query="KYOTO")

    # Assert: case-insensitive, and the snippet shows the matching message
    assert len(results) == 1
    _, snippet = results[0]
    assert snippet is not None and "Kyoto" in snippet


# ----------------------------------------------------------------------------------------------------
@pytest.mark.django_db(transaction=True)
def test_search_does_not_match_json_keys(default_user):
    # Arrange: "message" appears as a JSON key in every conversation_log
    make_conversation(default_user, title="Notes", messages=["hello there"])

    # Act
    results = ConversationAdapters.search_conversation_sessions(default_user, query="message")

    # Assert
    assert results == []


# ----------------------------------------------------------------------------------------------------
@pytest.mark.django_db(transaction=True)
def test_search_is_scoped_to_user(default_user, default_user3):
    # Arrange
    make_conversation(default_user, title="Kyoto plan", messages=["kyoto"])
    make_conversation(default_user3, title="Kyoto other", messages=["kyoto"])

    # Act
    results = ConversationAdapters.search_conversation_sessions(default_user, query="kyoto")

    # Assert
    assert [conversation.title for conversation, _ in results] == ["Kyoto plan"]


# ----------------------------------------------------------------------------------------------------
@pytest.mark.django_db(transaction=True)
def test_search_empty_query_returns_no_results(default_user):
    # Arrange
    make_conversation(default_user, title="Kyoto plan", messages=["kyoto"])

    # Assert
    assert ConversationAdapters.search_conversation_sessions(default_user, query="") == []
    assert ConversationAdapters.search_conversation_sessions(default_user, query="   ") == []


# ----------------------------------------------------------------------------------------------------
@pytest.mark.django_db(transaction=True)
def test_search_orders_newest_first_and_caps_results(default_user):
    # Arrange
    for index in range(5):
        make_conversation(default_user, title=f"kyoto-{index}", messages=["kyoto"])

    # Act
    results = ConversationAdapters.search_conversation_sessions(default_user, query="kyoto", limit=3)

    # Assert: capped, most recently updated first
    assert [conversation.title for conversation, _ in results] == ["kyoto-4", "kyoto-3", "kyoto-2"]


# ----------------------------------------------------------------------------------------------------
@pytest.mark.django_db(transaction=True)
def test_search_endpoint_returns_session_fields_and_snippet(client, api_user, default_user):
    # Arrange
    make_conversation(default_user, title="Notes", messages=["the train to Kyoto leaves at nine"])
    headers = {"Authorization": f"Bearer {api_user.token}"}

    # Act
    response = client.get("/api/chat/sessions/search?q=kyoto", headers=headers)

    # Assert
    assert response.status_code == 200
    sessions = json.loads(response.content)
    assert len(sessions) == 1
    assert sessions[0]["slug"] == "Notes"
    assert "Kyoto" in sessions[0]["snippet"]
    assert sessions[0]["conversation_id"]


# ----------------------------------------------------------------------------------------------------
@pytest.mark.django_db(transaction=True)
def test_search_endpoint_empty_query_returns_empty_list(client, api_user, default_user):
    # Arrange
    make_conversation(default_user, title="Kyoto plan", messages=["kyoto"])
    headers = {"Authorization": f"Bearer {api_user.token}"}

    # Act
    response = client.get("/api/chat/sessions/search", headers=headers)

    # Assert
    assert response.status_code == 200
    assert json.loads(response.content) == []
