
import os
import requests
import pytest

BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")
SESSION_ID = 5
AGENT_URL = f"{BASE_URL}/api/agent/ask"


def ask_agent(question):
    response = requests.post(
        AGENT_URL,
        json={
            "question": question,
            "session_id": SESSION_ID
        },
        timeout=120
    )

    assert response.status_code == 200, response.text
    return response.json()


def test_anomaly_alerts():
    result = ask_agent("What anomalies were detected in this session?")

    assert result["intent"] == "alerts"
    assert "visual_anomaly" in result["answer"].lower()
    assert "10" in result["answer"]


def test_session_summary():
    result = ask_agent("Summarize the security activity in this session")

    assert result["intent"] == "summary"
    assert "21" in result["answer"]
    assert "10" in result["answer"]


def test_timestamp_event():
    result = ask_agent("What happened at 10 seconds?")

    assert result["intent"] == "timestamp_event"
    assert "10" in result["answer"]


def test_green_markers():
    result = ask_agent("Find all green markers")

    assert result["intent"] == "observations"
    assert "marker_green" in result["answer"]


def test_blue_markers():
    result = ask_agent("Find all blue markers")

    assert result["intent"] == "observations"
    assert "marker_blue" in result["answer"]


def test_geometric_shapes():
    result = ask_agent("Find all geometric shapes")

    assert result["intent"] == "objects"
    assert "geometric" in result["answer"].lower() or \
           "graphic" in result["answer"].lower()


def test_vehicle_search():
    result = ask_agent("Find all vehicles")

    assert result["intent"] == "objects"
    assert "no matching" in result["answer"].lower() or \
           "no vehicle" in result["answer"].lower() or \
           "0 vehicle" in result["answer"].lower()


def test_invalid_session():
    response = requests.post(
        AGENT_URL,
        json={
            "question": "Summarize this session",
            "session_id": 999999
        },
        timeout=30
    )

    assert response.status_code == 404
