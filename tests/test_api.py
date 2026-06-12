from fastapi.testclient import TestClient

from pybrow.api.app import create_app


def test_execute_requires_authentication():
    client = TestClient(create_app(testing=True))

    response = client.post("/execute", json={"code": "print('x')"})

    assert response.status_code == 401


def test_execute_accepts_job_and_returns_id():
    client = TestClient(create_app(testing=True))

    response = client.post(
        "/execute",
        headers={"Authorization": "Bearer test-token", "X-Tenant-ID": "tenant-a"},
        json={"code": "print('x')"},
    )

    assert response.status_code == 202
    body = response.json()
    assert body["execution_id"].startswith("exec_")
    assert body["status"] == "queued"


def test_log_stream_endpoint_returns_server_sent_events():
    client = TestClient(create_app(testing=True))
    create_response = client.post(
        "/execute",
        headers={"Authorization": "Bearer test-token", "X-Tenant-ID": "tenant-a"},
        json={"code": "print('x')"},
    )
    execution_id = create_response.json()["execution_id"]

    response = client.get(
        f"/execution/{execution_id}/logs/stream",
        headers={"Authorization": "Bearer test-token", "X-Tenant-ID": "tenant-a"},
    )

    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]
    assert "event: stdout" in response.text
