from src.data import CUSTOMERS, ORDERS, PRODUCTS, POLICIES, RETURNS


def test_customers_have_required_fields():
    assert len(CUSTOMERS) >= 20
    for c in CUSTOMERS:
        assert "id" in c
        assert "name" in c
        assert "email" in c
        assert "tier" in c


def test_orders_reference_valid_customers():
    customer_ids = {c["id"] for c in CUSTOMERS}
    assert len(ORDERS) >= 50
    for o in ORDERS:
        assert o["customer_id"] in customer_ids
        assert o["status"] in ("processing", "shipped", "delivered", "cancelled")


def test_products_have_required_fields():
    assert len(PRODUCTS) >= 30
    for p in PRODUCTS:
        assert "id" in p
        assert "name" in p
        assert "price" in p
        assert "category" in p


def test_policies_exist():
    assert "refund" in POLICIES
    assert "return" in POLICIES
    assert "shipping" in POLICIES
    assert "exchange" in POLICIES


def test_returns_reference_valid_orders():
    order_ids = {o["id"] for o in ORDERS}
    assert len(RETURNS) >= 1
    for r in RETURNS:
        assert r["order_id"] in order_ids
        assert "rma_number" in r
        assert "reason" in r
        assert "status" in r
