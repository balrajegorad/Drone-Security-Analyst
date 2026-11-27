
import os
import requests

BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")

SESSION_ID = 5
ALERT_ID = 1


def get_json(url, params=None):
    response = requests.get(url, params=params, timeout=30)
    assert response.status_code == 200, response.text
    return response.json()


def test_list_alerts():
    data = get_json(
        f"{BASE_URL}/api/alerts/",
        params={"session_id": SESSION_ID}
    )
    assert data is not None
    assert len(data) > 0


def test_get_alert_details():
    data = get_json(f"{BASE_URL}/api/alerts/{ALERT_ID}")
    assert data is not None


def test_acknowledge_alert():
    response = requests.patch(
        f"{BASE_URL}/api/alerts/{ALERT_ID}/acknowledge",
        timeout=30
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["acknowledged"] is True


def test_list_sessions():
    data = get_json(f"{BASE_URL}/api/sessions")
    assert data is not None
    assert len(data) > 0


def test_get_session_details():
    data = get_json(f"{BASE_URL}/api/sessions/{SESSION_ID}")
    assert data is not None


def test_get_session_frames():
    data = get_json(f"{BASE_URL}/api/sessions/{SESSION_ID}/frames")
    assert data is not None
    assert len(data) > 0


def test_get_session_observations():
    data = get_json(
        f"{BASE_URL}/api/sessions/{SESSION_ID}/observations"
    )
    assert data is not None
    assert len(data) > 0


def test_filter_anomaly_observations():
    data = get_json(
        f"{BASE_URL}/api/sessions/{SESSION_ID}/observations",
        params={"observation_type": "anomaly_check"}
    )
    assert data is not None
    assert len(data) == 8


def test_semantic_frame_search():
    data = get_json(
        f"{BASE_URL}/api/search/frames",
        params={
            "query": "red anomaly",
            "session_id": SESSION_ID,
            "limit": 5
        }
    )
    assert data is not None
    assert len(data) > 0


def test_object_search():
    data = get_json(
        f"{BASE_URL}/api/search/objects",
        params={
            "object_type": "graphic marker",
            "session_id": SESSION_ID
        }
    )
    assert data is not None
    assert len(data) > 0
