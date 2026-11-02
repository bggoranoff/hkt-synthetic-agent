"""Deterministic mock e-commerce data for the ShopFlow support agent."""

import random
import string

_rng = random.Random(42)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_FIRST_NAMES = [
    "Alice", "Bob", "Carol", "David", "Eve", "Frank", "Grace", "Hank",
    "Iris", "Jack", "Karen", "Leo", "Mona", "Nick", "Olivia", "Paul",
    "Quinn", "Rita", "Sam", "Tina", "Uma", "Vince", "Wendy", "Xander",
]

_LAST_NAMES = [
    "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller",
    "Davis", "Rodriguez", "Martinez", "Hernandez", "Lopez", "Gonzalez",
    "Wilson", "Anderson", "Thomas", "Taylor", "Moore", "Jackson", "Martin",
    "Lee", "Perez", "Thompson", "White",
]

_PRODUCT_CATALOG = [
    # Electronics
    ("Wireless Mouse", "electronics", 29.99),
    ("Mechanical Keyboard", "electronics", 89.99),
    ("USB-C Hub", "electronics", 49.99),
    ("Noise-Cancelling Headphones", "electronics", 199.99),
    ("Webcam HD 1080p", "electronics", 59.99),
    ("Portable Charger 10000mAh", "electronics", 34.99),
    ("Bluetooth Speaker", "electronics", 44.99),
    ("Monitor Stand", "electronics", 39.99),
    ("HDMI Cable 6ft", "electronics", 12.99),
    ("Laptop Sleeve 15in", "electronics", 24.99),
    # Clothing
    ("Cotton T-Shirt", "clothing", 19.99),
    ("Denim Jeans", "clothing", 49.99),
    ("Running Shoes", "clothing", 79.99),
    ("Winter Jacket", "clothing", 129.99),
    ("Baseball Cap", "clothing", 14.99),
    ("Wool Scarf", "clothing", 29.99),
    ("Leather Belt", "clothing", 34.99),
    ("Crew Socks 6-Pack", "clothing", 12.99),
    ("Hoodie", "clothing", 44.99),
    ("Polo Shirt", "clothing", 29.99),
    # Home
    ("Ceramic Mug Set", "home", 24.99),
    ("Throw Blanket", "home", 39.99),
    ("Scented Candle", "home", 16.99),
    ("Kitchen Towel Set", "home", 14.99),
    ("Wall Clock", "home", 34.99),
    ("Desk Lamp", "home", 42.99),
    ("Plant Pot", "home", 18.99),
    ("Storage Basket", "home", 22.99),
    ("Picture Frame 8x10", "home", 15.99),
    ("Doormat", "home", 19.99),
]

_TIERS = ["gold", "silver", "bronze"]
_STATUSES = ["processing", "shipped", "delivered", "cancelled"]


def _tracking_number() -> str:
    return "TRK" + "".join(_rng.choices(string.digits, k=10))


# ---------------------------------------------------------------------------
# Customers (~20)
# ---------------------------------------------------------------------------

CUSTOMERS: list[dict] = []
_used_emails: set[str] = set()

for _i in range(20):
    first = _rng.choice(_FIRST_NAMES)
    last = _rng.choice(_LAST_NAMES)
    email_base = f"{first.lower()}.{last.lower()}"
    email = f"{email_base}@example.com"
    # Ensure unique emails
    while email in _used_emails:
        email = f"{email_base}{_rng.randint(1, 99)}@example.com"
    _used_emails.add(email)

    CUSTOMERS.append(
        {
            "id": f"C-{1001 + _i}",
            "name": f"{first} {last}",
            "email": email,
            "tier": _rng.choice(_TIERS),
            "phone": f"+1-555-{_rng.randint(100, 999)}-{_rng.randint(1000, 9999)}",
        }
    )

_customer_ids = [c["id"] for c in CUSTOMERS]

# ---------------------------------------------------------------------------
# Products (~30)
# ---------------------------------------------------------------------------

PRODUCTS: list[dict] = []

for _i, (name, category, price) in enumerate(_PRODUCT_CATALOG):
    PRODUCTS.append(
        {
            "id": f"P-{100 + _i}",
            "name": name,
            "price": price,
            "category": category,
            "in_stock": _rng.choice([True, True, True, False]),  # ~75% in stock
            "rating": round(_rng.uniform(3.0, 5.0), 1),
        }
    )

# ---------------------------------------------------------------------------
# Orders (~50)
# ---------------------------------------------------------------------------

ORDERS: list[dict] = []

for _i in range(50):
    status = _rng.choice(_STATUSES)
    num_items = _rng.randint(1, 4)
    items = []
    chosen_products = _rng.sample(PRODUCTS, k=num_items)
    for prod in chosen_products:
        qty = _rng.randint(1, 3)
        items.append(
            {
                "product_id": prod["id"],
                "name": prod["name"],
                "quantity": qty,
                "price": prod["price"],
            }
        )
    total = round(sum(item["price"] * item["quantity"] for item in items), 2)
    placed_days_ago = _rng.randint(1, 60)

    order: dict = {
        "id": f"ORD-{5001 + _i}",
        "customer_id": _rng.choice(_customer_ids),
        "status": status,
        "items": items,
        "total": total,
        "placed_days_ago": placed_days_ago,
        "refunded": _rng.random() < 0.10,
    }

    if status == "delivered":
        order["delivered_days_ago"] = _rng.randint(0, placed_days_ago)
        order["tracking"] = _tracking_number()
    elif status == "shipped":
        order["tracking"] = _tracking_number()

    ORDERS.append(order)

# ---------------------------------------------------------------------------
# Policies
# ---------------------------------------------------------------------------

POLICIES: dict[str, str] = {
    "refund": (
        "Refunds are available within 14 days of delivery. Once a refund is "
        "approved, it will be processed within 5-7 business days back to the "
        "original payment method. Items must be unused and in original packaging. "
        "Damaged or defective items may be eligible for refund beyond the standard "
        "window — these cases are reviewed individually."
    ),
    "return": (
        "Returns are accepted within 30 days of delivery. Items must be in "
        "their original condition with all tags attached. A prepaid return "
        "shipping label will be provided once the return is initiated. "
        "Return requests generate an RMA number for tracking. "
        "Wrong or damaged items can be returned at no cost to the customer."
    ),
    "shipping": (
        "Standard shipping takes 3-5 business days. Expedited shipping "
        "(1-2 business days) is available for an additional fee. Free standard "
        "shipping is offered on orders over $50. "
        "Tracking information is emailed once the order ships."
    ),
    "warranty": (
        "All electronics products come with a 1-year limited warranty covering "
        "manufacturer defects. Clothing and home items are covered for 90 days. "
        "Warranty claims require proof of purchase. "
        "For warranty service, contact support with your order number and a "
        "description of the issue."
    ),
    "exchange": (
        "Exchanges are available within 30 days of delivery for items of equal "
        "or lesser value. For items of greater value, the customer pays the "
        "difference. Exchanges ship within 2-3 business days of receiving the "
        "original item."
    ),
}

# ---------------------------------------------------------------------------
# Return / RMA Tracking
# ---------------------------------------------------------------------------

RETURNS: list[dict] = []

_rma_statuses = ["initiated", "in_transit", "received", "inspected", "completed"]
for _i in range(10):
    _order = _rng.choice([o for o in ORDERS if o["status"] == "delivered"])
    RETURNS.append({
        "rma_number": f"RMA-{7001 + _i}",
        "order_id": _order["id"],
        "customer_id": _order["customer_id"],
        "reason": _rng.choice(["changed_mind", "defective", "wrong_item", "damaged_in_shipping", "not_as_described"]),
        "status": _rng.choice(_rma_statuses),
        "created_days_ago": _rng.randint(1, 20),
    })
