"""
Tests for restocking order API endpoints.
"""
import pytest


@pytest.fixture
def forecasts(client):
    """Demand forecasts keyed by SKU (source of cost and lead time)."""
    return {f["item_sku"]: f for f in client.get("/api/demand").json()}


class TestRestockingOrderEndpoints:
    """Test suite for restocking order endpoints."""

    def test_get_restocking_orders_empty(self, client):
        """Test that no orders exist before any are submitted."""
        response = client.get("/api/restocking/orders")
        assert response.status_code == 200
        assert response.json() == []

    def test_place_restocking_order(self, client, forecasts):
        """Test submitting a valid order."""
        sku = "WDG-001"
        payload = {"lines": [{"sku": sku, "quantity": 10}], "budget": 1000}
        response = client.post("/api/restocking/orders", json=payload)
        assert response.status_code == 201

        order = response.json()
        assert order["order_number"].startswith("RST-")
        assert order["status"] == "Submitted"
        assert order["budget"] == 1000
        assert len(order["lines"]) == 1

        line = order["lines"][0]
        assert line["sku"] == sku
        assert line["name"] == forecasts[sku]["item_name"]
        assert line["quantity"] == 10
        assert line["supplier"] == forecasts[sku]["supplier"]
        assert abs(order["total_cost"] - 10 * forecasts[sku]["unit_cost"]) < 0.01
        assert "T" in order["order_date"]
        assert "T" in order["expected_delivery"]

    def test_lead_time_is_max_of_lines(self, client, forecasts):
        """Test that order lead time is the slowest line's lead time."""
        skus = ["FLT-405", "MTR-304"]
        payload = {"lines": [{"sku": s, "quantity": 1} for s in skus], "budget": 100000}
        order = client.post("/api/restocking/orders", json=payload).json()
        expected = max(forecasts[s]["lead_time_days"] for s in skus)
        assert order["lead_time_days"] == expected

    def test_server_ignores_client_cost(self, client, forecasts):
        """Test that unit cost comes from the server, not the request."""
        payload = {"lines": [{"sku": "FLT-405", "quantity": 2, "unit_cost": 0.01}], "budget": 1000}
        order = client.post("/api/restocking/orders", json=payload).json()
        assert order["lines"][0]["unit_cost"] == forecasts["FLT-405"]["unit_cost"]

    def test_over_budget_rejected(self, client):
        """Test that an order exceeding the budget is rejected."""
        payload = {"lines": [{"sku": "MTR-304", "quantity": 100}], "budget": 10}
        response = client.post("/api/restocking/orders", json=payload)
        assert response.status_code == 400
        assert "budget" in response.json()["detail"].lower()
        assert client.get("/api/restocking/orders").json() == []

    def test_unknown_sku_rejected(self, client):
        """Test that an unknown SKU is rejected."""
        payload = {"lines": [{"sku": "NOPE-000", "quantity": 1}], "budget": 1000}
        response = client.post("/api/restocking/orders", json=payload)
        assert response.status_code == 400
        assert "unknown sku" in response.json()["detail"].lower()

    def test_duplicate_sku_rejected(self, client):
        """Test that the same SKU on two lines is rejected."""
        payload = {"lines": [{"sku": "FLT-405", "quantity": 1}, {"sku": "FLT-405", "quantity": 2}], "budget": 1000}
        assert client.post("/api/restocking/orders", json=payload).status_code == 400

    @pytest.mark.parametrize("payload", [
        {"lines": [], "budget": 100},
        {"lines": [{"sku": "FLT-405", "quantity": 0}], "budget": 100},
        {"lines": [{"sku": "FLT-405", "quantity": -5}], "budget": 100},
        {"lines": [{"sku": "FLT-405", "quantity": 1}], "budget": -1},
        {"lines": [{"sku": "FLT-405", "quantity": 1}]},
    ])
    def test_invalid_payload_rejected(self, client, payload):
        """Test request validation (empty lines, non-positive quantity, bad budget)."""
        assert client.post("/api/restocking/orders", json=payload).status_code == 422

    def test_orders_listed_newest_first(self, client):
        """Test GET returns submitted orders newest first with sequential numbers."""
        for sku in ["FLT-405", "GSK-203"]:
            client.post("/api/restocking/orders", json={"lines": [{"sku": sku, "quantity": 1}], "budget": 1000})

        data = client.get("/api/restocking/orders").json()
        assert len(data) == 2
        assert data[0]["lines"][0]["sku"] == "GSK-203"
        assert data[0]["order_number"].endswith("0002")
        assert data[1]["order_number"].endswith("0001")
