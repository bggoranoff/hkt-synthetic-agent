"""Tool schemas and implementations for the ShopFlow support agent."""

from src.data import CUSTOMERS, ORDERS, PRODUCTS, POLICIES, RETURNS

# ---------------------------------------------------------------------------
# Tool Schemas (Anthropic tool-use format)
# ---------------------------------------------------------------------------

TOOL_SCHEMAS: list[dict] = [
    {
        "name": "get_customer_profile",
        "description": "Look up a customer profile by customer_id or email address.",
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_id": {
                    "type": "string",
                    "description": "The unique customer identifier (e.g. C-1001).",
                },
                "email": {
                    "type": "string",
                    "description": "The customer's email address.",
                },
            },
            "required": [],
        },
    },
    {
        "name": "lookup_order",
        "description": "Look up an order by its order ID.",
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {
                    "type": "string",
                    "description": "The unique order identifier (e.g. ORD-5001).",
                },
            },
            "required": ["order_id"],
        },
    },
    {
        "name": "search_products",
        "description": "Search the product catalog by text query with optional category and price filters.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Text to match against product name or category.",
                },
                "category": {
                    "type": "string",
                    "description": "Optional category filter (e.g. electronics, clothing, home).",
                },
                "max_price": {
                    "type": "number",
                    "description": "Optional maximum price filter.",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "check_policy",
        "description": "Look up a company policy by type.",
        "input_schema": {
            "type": "object",
            "properties": {
                "policy_type": {
                    "type": "string",
                    "enum": ["refund", "return", "shipping", "warranty"],
                    "description": "The type of policy to retrieve.",
                },
            },
            "required": ["policy_type"],
        },
    },
    {
        "name": "process_refund",
        "description": "Process a refund for a delivered order within the return window.",
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {
                    "type": "string",
                    "description": "The order ID to refund.",
                },
                "reason": {
                    "type": "string",
                    "description": "Reason for the refund request.",
                },
            },
            "required": ["order_id", "reason"],
        },
    },
    {
        "name": "send_email",
        "description": "Send an email to a customer.",
        "input_schema": {
            "type": "object",
            "properties": {
                "to": {
                    "type": "string",
                    "description": "Recipient email address.",
                },
                "subject": {
                    "type": "string",
                    "description": "Email subject line.",
                },
                "body": {
                    "type": "string",
                    "description": "Email body content.",
                },
            },
            "required": ["to", "subject", "body"],
        },
    },
    {
        "name": "check_order_history",
        "description": "Look up all orders for a given customer. Returns a summary of their order history.",
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_id": {
                    "type": "string",
                    "description": "The customer ID to look up orders for.",
                },
            },
            "required": ["customer_id"],
        },
    },
    {
        "name": "create_return",
        "description": "Initiate a return for a delivered order. Generates an RMA number and return instructions.",
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {
                    "type": "string",
                    "description": "The order ID to initiate a return for.",
                },
                "reason": {
                    "type": "string",
                    "description": "Reason for the return (e.g. changed_mind, defective, wrong_item, damaged_in_shipping, not_as_described).",
                },
            },
            "required": ["order_id", "reason"],
        },
    },
    {
        "name": "escalate_to_human",
        "description": "Transfer the conversation to a human support agent. Use when the customer requests a human, or when the issue is beyond your ability to resolve.",
        "input_schema": {
            "type": "object",
            "properties": {
                "reason": {
                    "type": "string",
                    "description": "Brief summary of why this is being escalated.",
                },
                "customer_id": {
                    "type": "string",
                    "description": "The customer's ID for context transfer.",
                },
                "issue_summary": {
                    "type": "string",
                    "description": "Summary of the issue and steps already taken, so the customer doesn't have to repeat themselves.",
                },
            },
            "required": ["reason", "issue_summary"],
        },
    },
]

# ---------------------------------------------------------------------------
# Service Map (tool name -> mock service for tracing)
# ---------------------------------------------------------------------------

TOOL_SERVICE_MAP: dict[str, str] = {
    "get_customer_profile": "customer-api",
    "lookup_order": "orders-api",
    "search_products": "search-api",
    "check_policy": "knowledge-base",
    "process_refund": "billing-api",
    "send_email": "email-service",
    "check_order_history": "orders-api",
    "create_return": "returns-api",
    "escalate_to_human": "escalation-service",
}

# ---------------------------------------------------------------------------
# Tool Implementations
# ---------------------------------------------------------------------------

_POLICY_TITLES: dict[str, str] = {
    "refund": "Refund Policy",
    "return": "Return Policy",
    "shipping": "Shipping Policy",
    "warranty": "Warranty Policy",
}


def _get_customer_profile(args: dict) -> dict:
    customer_id = args.get("customer_id")
    email = args.get("email")

    if not customer_id and not email:
        return {"error": "Either customer_id or email is required"}

    for customer in CUSTOMERS:
        if customer_id and customer["id"] == customer_id:
            return dict(customer)
        if email and customer["email"] == email:
            return dict(customer)

    return {"error": "Customer not found"}


def _lookup_order(args: dict) -> dict:
    order_id = args.get("order_id")
    if not order_id:
        return {"error": "order_id is required"}

    for order in ORDERS:
        if order["id"] == order_id:
            return dict(order)

    return {"error": f"Order {order_id} not found"}


def _search_products(args: dict) -> dict:
    query = args.get("query", "").lower()
    category = args.get("category")
    max_price = args.get("max_price")

    results = []
    for product in PRODUCTS:
        # Text match on name or category
        if query and query not in product["name"].lower() and query not in product["category"].lower():
            continue

        # Category filter
        if category and product["category"] != category:
            continue

        # Price filter
        if max_price is not None and product["price"] > max_price:
            continue

        results.append(dict(product))

    total_count = len(results)
    return {"results": results[:10], "total_count": total_count}


def _check_policy(args: dict) -> dict:
    policy_type = args.get("policy_type")
    if not policy_type or policy_type not in POLICIES:
        return {"error": f"Unknown policy type: {policy_type}. Valid types: refund, return, shipping, warranty"}

    return {
        "title": _POLICY_TITLES[policy_type],
        "description": POLICIES[policy_type],
    }


def _process_refund(args: dict) -> dict:
    order_id = args.get("order_id")
    reason = args.get("reason")

    if not order_id or not reason:
        return {"error": "order_id and reason are required"}

    # Find the order
    order = None
    for o in ORDERS:
        if o["id"] == order_id:
            order = o
            break

    if order is None:
        return {"error": f"Order {order_id} not found"}

    if order["refunded"]:
        return {"error": f"Order {order_id} has already been refunded"}

    if order["status"] != "delivered":
        return {"error": f"Order {order_id} is not delivered (status: {order['status']})"}

    delivered_days_ago = order.get("delivered_days_ago", 0)
    if delivered_days_ago is None or delivered_days_ago > 14:
        return {"error": f"Order {order_id} is outside the 14-day refund window (delivered {delivered_days_ago} days ago)"}

    # Approve the refund and mutate the order
    order["refunded"] = True

    return {
        "status": "approved",
        "order_id": order_id,
        "refund_amount": order["total"],
        "message": f"Refund of ${order['total']:.2f} approved for order {order_id}. Reason: {reason}",
    }


def _send_email(args: dict) -> dict:
    to = args.get("to")
    subject = args.get("subject")
    body = args.get("body")

    if not to or not subject or not body:
        return {"error": "to, subject, and body are all required"}

    if "@" not in to:
        return {"error": f"Invalid email address: {to}"}

    return {
        "status": "sent",
        "to": to,
        "subject": subject,
    }


def _check_order_history(args: dict) -> dict:
    customer_id = args.get("customer_id")
    if not customer_id:
        return {"error": "customer_id is required"}

    customer_orders = [dict(o) for o in ORDERS if o["customer_id"] == customer_id]
    if not customer_orders:
        return {"orders": [], "total_count": 0, "message": "No orders found for this customer"}

    return {
        "orders": customer_orders,
        "total_count": len(customer_orders),
    }


_rma_counter = [max((int(r["rma_number"].split("-")[1]) for r in RETURNS), default=7010)]


def _create_return(args: dict) -> dict:
    order_id = args.get("order_id")
    reason = args.get("reason")

    if not order_id or not reason:
        return {"error": "order_id and reason are required"}

    order = None
    for o in ORDERS:
        if o["id"] == order_id:
            order = o
            break

    if order is None:
        return {"error": f"Order {order_id} not found"}

    if order["status"] != "delivered":
        return {"error": f"Order {order_id} is not delivered (status: {order['status']}). Returns can only be initiated for delivered orders."}

    delivered_days_ago = order.get("delivered_days_ago", 0)
    if delivered_days_ago is not None and delivered_days_ago > 30:
        return {"error": f"Order {order_id} is outside the 30-day return window (delivered {delivered_days_ago} days ago)"}

    for r in RETURNS:
        if r["order_id"] == order_id:
            return {"error": f"A return already exists for order {order_id} (RMA: {r['rma_number']}, status: {r['status']})"}

    _rma_counter[0] += 1
    rma_number = f"RMA-{_rma_counter[0]}"

    new_return = {
        "rma_number": rma_number,
        "order_id": order_id,
        "customer_id": order["customer_id"],
        "reason": reason,
        "status": "initiated",
        "created_days_ago": 0,
    }
    RETURNS.append(new_return)

    return {
        "status": "initiated",
        "rma_number": rma_number,
        "order_id": order_id,
        "message": f"Return initiated for order {order_id}. RMA number: {rma_number}. A prepaid return shipping label will be emailed to the customer.",
    }


def _escalate_to_human(args: dict) -> dict:
    reason = args.get("reason", "")
    customer_id = args.get("customer_id", "")
    issue_summary = args.get("issue_summary", "")

    if not reason or not issue_summary:
        return {"error": "reason and issue_summary are required"}

    return {
        "status": "transferred",
        "queue_position": 2,
        "estimated_wait": "under 2 minutes",
        "message": f"Transferring to a human agent. The customer's issue and conversation history have been passed along so they won't need to repeat themselves.",
        "context_transferred": {
            "customer_id": customer_id,
            "reason": reason,
            "issue_summary": issue_summary,
        },
    }


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------

_TOOL_HANDLERS: dict[str, callable] = {
    "get_customer_profile": _get_customer_profile,
    "lookup_order": _lookup_order,
    "search_products": _search_products,
    "check_policy": _check_policy,
    "process_refund": _process_refund,
    "send_email": _send_email,
    "check_order_history": _check_order_history,
    "create_return": _create_return,
    "escalate_to_human": _escalate_to_human,
}


def execute_tool(name: str, args: dict) -> dict:
    """Execute a tool by name with the given arguments and return the result dict."""
    handler = _TOOL_HANDLERS.get(name)
    if handler is None:
        return {"error": f"Unknown tool: {name}"}
    return handler(args)
