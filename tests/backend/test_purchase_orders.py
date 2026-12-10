"""
Tests for purchase order API endpoints.
"""


def _payload(backlog_item_id, **overrides):
    data = {
        "backlog_item_id": backlog_item_id,
        "supplier_name": "Acme Supply",
        "quantity": 100,
        "unit_cost": 12.5,
        "expected_delivery_date": "2025-12-01",
        "notes": "rush",
    }
    data.update(overrides)
    return data


class TestPurchaseOrderEndpoints:
    """Test suite for purchase order endpoints."""

    def _backlog_id(self, client):
        return client.get("/api/backlog").json()[0]["id"]

    def test_create_purchase_order(self, client):
        """Test creating a purchase order for a backlog item."""
        backlog_id = self._backlog_id(client)
        response = client.post("/api/purchase-orders", json=_payload(backlog_id))
        assert response.status_code == 201

        po = response.json()
        assert po["backlog_item_id"] == backlog_id
        assert po["supplier_name"] == "Acme Supply"
        assert po["status"] == "Pending"
        assert po["id"].startswith("PO-")
        assert "created_date" in po

    def test_get_purchase_order_by_backlog_item(self, client):
        """Test fetching a PO by its backlog item id."""
        backlog_id = self._backlog_id(client)
        created = client.post("/api/purchase-orders", json=_payload(backlog_id)).json()

        response = client.get(f"/api/purchase-orders/{backlog_id}")
        assert response.status_code == 200
        assert response.json()["id"] == created["id"]

    def test_backlog_reflects_purchase_order(self, client):
        """Test that /api/backlog exposes the PO id once created."""
        backlog_id = self._backlog_id(client)
        po = client.post("/api/purchase-orders", json=_payload(backlog_id)).json()

        item = next(b for b in client.get("/api/backlog").json() if b["id"] == backlog_id)
        assert item["has_purchase_order"] is True
        assert item["purchase_order_id"] == po["id"]

    def test_duplicate_purchase_order_rejected(self, client):
        """Test that a backlog item can only have one PO."""
        backlog_id = self._backlog_id(client)
        client.post("/api/purchase-orders", json=_payload(backlog_id))
        response = client.post("/api/purchase-orders", json=_payload(backlog_id))
        assert response.status_code == 409

    def test_create_purchase_order_unknown_backlog_item(self, client):
        """Test creating a PO for a nonexistent backlog item."""
        response = client.post("/api/purchase-orders", json=_payload("nonexistent-999"))
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    def test_create_purchase_order_invalid_quantity(self, client):
        """Test that a non-positive quantity is rejected."""
        response = client.post(
            "/api/purchase-orders", json=_payload(self._backlog_id(client), quantity=0)
        )
        assert response.status_code == 400

    def test_get_nonexistent_purchase_order(self, client):
        """Test fetching a PO that doesn't exist."""
        response = client.get("/api/purchase-orders/nonexistent-999")
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()
