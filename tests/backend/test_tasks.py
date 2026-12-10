"""
Tests for tasks API endpoints.
"""


class TestTasksEndpoints:
    """Test suite for task CRUD endpoints."""

    def test_get_tasks_empty(self, client):
        """Test that tasks start empty."""
        response = client.get("/api/tasks")
        assert response.status_code == 200
        assert response.json() == []

    def test_create_task(self, client):
        """Test creating a task."""
        payload = {"title": "Review stock", "priority": "high", "dueDate": "2025-10-08"}
        response = client.post("/api/tasks", json=payload)
        assert response.status_code == 201

        task = response.json()
        assert task["title"] == "Review stock"
        assert task["priority"] == "high"
        assert task["dueDate"] == "2025-10-08"
        assert task["status"] == "pending"
        assert isinstance(task["id"], int)

    def test_create_task_empty_title(self, client):
        """Test that an empty title is rejected."""
        response = client.post("/api/tasks", json={"title": "", "dueDate": "2025-10-08"})
        assert response.status_code == 422

    def test_get_tasks_newest_first(self, client):
        """Test that tasks are returned newest first."""
        client.post("/api/tasks", json={"title": "first", "dueDate": "2025-10-08"})
        client.post("/api/tasks", json={"title": "second", "dueDate": "2025-10-09"})

        titles = [t["title"] for t in client.get("/api/tasks").json()]
        assert titles == ["second", "first"]

    def test_task_ids_unique_after_delete(self, client):
        """Test that ids are not reused after a deletion."""
        a = client.post("/api/tasks", json={"title": "a", "dueDate": "2025-10-08"}).json()
        b = client.post("/api/tasks", json={"title": "b", "dueDate": "2025-10-08"}).json()
        client.delete(f"/api/tasks/{a['id']}")
        c = client.post("/api/tasks", json={"title": "c", "dueDate": "2025-10-08"}).json()
        assert c["id"] not in (a["id"], b["id"])

    def test_toggle_task(self, client):
        """Test toggling a task between pending and completed."""
        task = client.post("/api/tasks", json={"title": "t", "dueDate": "2025-10-08"}).json()

        response = client.patch(f"/api/tasks/{task['id']}")
        assert response.status_code == 200
        assert response.json()["status"] == "completed"

        response = client.patch(f"/api/tasks/{task['id']}")
        assert response.json()["status"] == "pending"

    def test_delete_task(self, client):
        """Test deleting a task."""
        task = client.post("/api/tasks", json={"title": "t", "dueDate": "2025-10-08"}).json()
        response = client.delete(f"/api/tasks/{task['id']}")
        assert response.status_code == 200
        assert client.get("/api/tasks").json() == []

    def test_toggle_nonexistent_task(self, client):
        """Test toggling a task that doesn't exist."""
        response = client.patch("/api/tasks/99999")
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    def test_delete_nonexistent_task(self, client):
        """Test deleting a task that doesn't exist."""
        response = client.delete("/api/tasks/99999")
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()
