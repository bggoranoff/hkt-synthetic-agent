from src.tools import execute_tool, TOOL_SCHEMAS


def test_all_tool_schemas_have_required_fields():
    names = {t["name"] for t in TOOL_SCHEMAS}
    assert names == {"get_customer_profile", "lookup_order", "search_products", "check_policy", "process_refund", "send_email", "check_order_history", "create_return", "escalate_to_human"}
    for t in TOOL_SCHEMAS:
        assert "description" in t
        assert "input_schema" in t


def test_get_customer_profile_found():
    from src.data import CUSTOMERS
    c = CUSTOMERS[0]
    result = execute_tool("get_customer_profile", {"customer_id": c["id"]})
    assert result["name"] == c["name"]
    assert result["email"] == c["email"]


def test_get_customer_profile_by_email():
    from src.data import CUSTOMERS
    c = CUSTOMERS[0]
    result = execute_tool("get_customer_profile", {"email": c["email"]})
    assert result["id"] == c["id"]


def test_get_customer_profile_not_found():
    result = execute_tool("get_customer_profile", {"customer_id": "C-9999"})
    assert "error" in result


def test_lookup_order_found():
    result = execute_tool("lookup_order", {"order_id": "ORD-5001"})
    assert result["id"] == "ORD-5001"
    assert "status" in result


def test_lookup_order_not_found():
    result = execute_tool("lookup_order", {"order_id": "ORD-9999"})
    assert "error" in result


def test_search_products():
    result = execute_tool("search_products", {"query": "headphones"})
    assert "results" in result


def test_search_products_with_category():
    result = execute_tool("search_products", {"query": "", "category": "electronics"})
    assert all(p["category"] == "electronics" for p in result["results"])


def test_check_policy():
    result = execute_tool("check_policy", {"policy_type": "refund"})
    assert "title" in result
    assert "14" in result["description"]


def test_check_policy_unknown():
    result = execute_tool("check_policy", {"policy_type": "nonexistent"})
    assert "error" in result


def test_process_refund_success():
    from src.data import ORDERS
    eligible = next(o for o in ORDERS if o["status"] == "delivered" and not o["refunded"] and (o.get("delivered_days_ago") or 0) <= 14)
    result = execute_tool("process_refund", {"order_id": eligible["id"], "reason": "not needed"})
    assert result.get("status") == "approved" or "error" not in result


def test_process_refund_already_refunded():
    from src.data import ORDERS
    refunded = next((o for o in ORDERS if o["refunded"]), None)
    if refunded:
        result = execute_tool("process_refund", {"order_id": refunded["id"], "reason": "test"})
        assert "error" in result


def test_send_email():
    result = execute_tool("send_email", {"to": "test@example.com", "subject": "Test", "body": "Hello"})
    assert result["status"] == "sent"


def test_check_order_history():
    from src.data import CUSTOMERS, ORDERS
    c = CUSTOMERS[0]
    expected_count = sum(1 for o in ORDERS if o["customer_id"] == c["id"])
    result = execute_tool("check_order_history", {"customer_id": c["id"]})
    assert result["total_count"] == expected_count


def test_check_order_history_no_orders():
    result = execute_tool("check_order_history", {"customer_id": "C-9999"})
    assert result["total_count"] == 0


def test_create_return_success():
    from src.data import ORDERS, RETURNS
    eligible = next(
        (o for o in ORDERS if o["status"] == "delivered" and (o.get("delivered_days_ago") or 0) <= 30
         and not any(r["order_id"] == o["id"] for r in RETURNS)),
        None,
    )
    if eligible:
        result = execute_tool("create_return", {"order_id": eligible["id"], "reason": "changed_mind"})
        assert result.get("status") == "initiated"
        assert "rma_number" in result


def test_create_return_not_delivered():
    from src.data import ORDERS
    processing = next((o for o in ORDERS if o["status"] == "processing"), None)
    if processing:
        result = execute_tool("create_return", {"order_id": processing["id"], "reason": "test"})
        assert "error" in result


def test_escalate_to_human():
    result = execute_tool("escalate_to_human", {"reason": "customer request", "issue_summary": "Customer wants manager", "customer_id": "C-1001"})
    assert result["status"] == "transferred"
    assert "estimated_wait" in result
