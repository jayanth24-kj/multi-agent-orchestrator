"""Generate deterministic synthetic retail data for ORCHESTRAI."""

from __future__ import annotations

import argparse
import random
from urllib.parse import urlsplit
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import create_engine, func, select, text

from app.config import settings
from app.database.models import Base


SEED = 20261217
ORDER_COUNT = 10_000
DATA_END = date(2026, 12, 15)
MONEY = Decimal("0.01")

TABLES = Base.metadata.tables


def money(value) -> Decimal:
    return Decimal(str(value)).quantize(MONEY, rounding=ROUND_HALF_UP)


def dt(value: date, hour: int = 12) -> datetime:
    return datetime.combine(value, time(hour), tzinfo=timezone.utc)


def between(rng, start: date, end: date) -> date:
    return start + timedelta(days=rng.randint(0, (end - start).days))


def weighted(rng, values):
    choices, weights = zip(*values)
    return rng.choices(choices, weights=weights, k=1)[0]


def generate():
    rng = random.Random(SEED)
    data = {name: [] for name in TABLES}

    # ---------------------------------------------------------
    # Categories
    # ---------------------------------------------------------
    category_names = [
        "Electronics", "Home and Kitchen", "Fashion",
        "Books and Media", "Sports and Outdoors",
        "Beauty and Personal Care", "Grocery",
    ]

    category_id = 1
    root_ids = []

    for name in category_names:
        root_ids.append(category_id)
        data["categories"].append({
            "id": category_id,
            "category_code": f"CAT-{category_id:03}",
            "name": name,
            "description": f"Synthetic retail category: {name}",
            "parent_id": None,
            "is_active": True,
        })
        category_id += 1

    subcategories = {
        "Electronics": ["Mobiles", "Laptops", "Accessories", "Audio"],
        "Home and Kitchen": ["Appliances", "Furniture", "Cookware"],
        "Fashion": ["Men", "Women", "Footwear"],
        "Books and Media": ["Books", "Stationery"],
        "Sports and Outdoors": ["Fitness", "Outdoor Gear"],
        "Beauty and Personal Care": ["Skincare", "Haircare"],
        "Grocery": ["Packaged Food", "Beverages"],
    }

    category_lookup = {}

    for root, children in subcategories.items():
        parent = next(
            row["id"] for row in data["categories"]
            if row["name"] == root
        )
        for child in children:
            data["categories"].append({
                "id": category_id,
                "category_code": f"CAT-{category_id:03}",
                "name": child,
                "description": f"Synthetic subcategory: {child}",
                "parent_id": parent,
                "is_active": True,
            })
            category_lookup[child] = category_id
            category_id += 1

    # ---------------------------------------------------------
    # Suppliers
    # ---------------------------------------------------------
    supplier_cities = [
        ("Mumbai", "Maharashtra"),
        ("Bengaluru", "Karnataka"),
        ("Chennai", "Tamil Nadu"),
        ("Hyderabad", "Telangana"),
        ("Pune", "Maharashtra"),
        ("Delhi", "Delhi"),
        ("Kolkata", "West Bengal"),
        ("Ahmedabad", "Gujarat"),
    ]

    for i in range(1, 21):
        city, state = supplier_cities[(i - 1) % len(supplier_cities)]
        data["suppliers"].append({
            "id": i,
            "supplier_code": f"SUP-{i:04}",
            "name": f"Synthetic Supplier {i:02}",
            "contact_name": f"Contact Person {i:02}",
            "contact_email": f"supplier{i:02}@example.com",
            "phone": f"+91-90000-{i:05}",
            "city": city,
            "state": state,
            "country": "India",
            "lead_time_days": rng.randint(3, 21),
            "is_active": rng.random() > 0.08,
        })

    # ---------------------------------------------------------
    # Warehouses
    # ---------------------------------------------------------
    warehouse_locations = [
        ("Bengaluru", "Karnataka"),
        ("Mumbai", "Maharashtra"),
        ("Delhi", "Delhi"),
        ("Chennai", "Tamil Nadu"),
        ("Hyderabad", "Telangana"),
        ("Kolkata", "West Bengal"),
        ("Pune", "Maharashtra"),
        ("Ahmedabad", "Gujarat"),
    ]

    for i, (city, state) in enumerate(warehouse_locations, 1):
        data["warehouses"].append({
            "id": i,
            "warehouse_code": f"WH-{i:03}",
            "name": f"{city} Distribution Centre",
            "city": city,
            "state": state,
            "country": "India",
            "capacity_units": rng.randint(20_000, 100_000),
            "is_active": True,
        })

    # ---------------------------------------------------------
    # Products
    # ---------------------------------------------------------
    product_specs = [
        ("Mobiles", "Smartphone", 8000, 85000),
        ("Laptops", "Laptop", 25000, 160000),
        ("Accessories", "Accessory", 200, 12000),
        ("Audio", "Audio Device", 800, 25000),
        ("Appliances", "Home Appliance", 1500, 65000),
        ("Furniture", "Furniture Item", 1500, 50000),
        ("Cookware", "Cookware Set", 300, 12000),
        ("Men", "Men's Apparel", 300, 8000),
        ("Women", "Women's Apparel", 300, 9000),
        ("Footwear", "Footwear", 500, 15000),
        ("Books", "Book", 100, 2500),
        ("Stationery", "Stationery Item", 30, 1500),
        ("Fitness", "Fitness Equipment", 500, 25000),
        ("Outdoor Gear", "Outdoor Product", 300, 18000),
        ("Skincare", "Skincare Product", 100, 6000),
        ("Haircare", "Haircare Product", 100, 4000),
        ("Packaged Food", "Packaged Food", 30, 1200),
        ("Beverages", "Beverage", 20, 800),
    ]

    for i in range(1, 81):
        subcategory, prefix, low, high = product_specs[(i - 1) % len(product_specs)]
        price = money(rng.randint(low, high))
        cost = money(price * Decimal(str(rng.uniform(0.48, 0.76))))

        data["products"].append({
            "id": i,
            "sku": f"SKU-{i:05}",
            "name": f"{prefix} Model {i:03}",
            "description": f"Synthetic {prefix.lower()} product for retail analytics.",
            "category_id": category_lookup[subcategory],
            "supplier_id": rng.randint(1, 20),
            "unit_cost": cost,
            "list_price": price,
            "weight_kg": Decimal(str(round(rng.uniform(0.05, 15), 3))),
            "is_active": rng.random() > 0.04,
        })

    products = {row["id"]: row for row in data["products"]}

    # ---------------------------------------------------------
    # Customers
    # ---------------------------------------------------------
    first_names = [
        "Aarav", "Vivaan", "Aditya", "Arjun", "Ishaan",
        "Ananya", "Diya", "Aadhya", "Ira", "Meera",
        "Rohan", "Kavya", "Neha", "Rahul", "Priya",
    ]
    last_names = [
        "Sharma", "Patel", "Reddy", "Iyer", "Nair",
        "Kumar", "Mehta", "Das", "Rao", "Singh",
        "Gupta", "Joshi", "Pillai", "Verma", "Menon",
    ]

    customer_locations = [
        ("Bengaluru", "Karnataka", "560001"),
        ("Mumbai", "Maharashtra", "400001"),
        ("Delhi", "Delhi", "110001"),
        ("Chennai", "Tamil Nadu", "600001"),
        ("Hyderabad", "Telangana", "500001"),
        ("Kolkata", "West Bengal", "700001"),
        ("Pune", "Maharashtra", "411001"),
        ("Ahmedabad", "Gujarat", "380001"),
        ("Kochi", "Kerala", "682001"),
        ("Jaipur", "Rajasthan", "302001"),
    ]

    for i in range(1, 2001):
        first = rng.choice(first_names)
        last = rng.choice(last_names)
        city, state, postal = rng.choice(customer_locations)

        signup = between(rng, date(2023, 1, 1), DATA_END)

        data["customers"].append({
            "id": i,
            "customer_code": f"CUS-{i:06}",
            "first_name": first,
            "last_name": last,
            "email": f"customer{i:05}@example.com",
            "phone": f"+91-80000-{i:05}",
            "city": city,
            "state": state,
            "country": "India",
            "postal_code": postal,
            "signup_date": signup,
            "segment": weighted(rng, [
                ("standard", 65), ("premium", 25), ("vip", 10),
            ]),
            "is_active": rng.random() > 0.05,
        })

    # ---------------------------------------------------------
    # Campaigns: four per year, with date windows
    # ---------------------------------------------------------
    campaign_channels = [
        "email", "social", "search", "affiliate",
        "display", "influencer",
    ]

    campaign_id = 1
    for year in (2024, 2025, 2026):
        for quarter in range(4):
            start = date(year, quarter * 3 + 1, 1)
            if quarter == 3:
                end = min(date(year, 12, 31), DATA_END)
            else:
                end = date(year, quarter * 3 + 4, 1) - timedelta(days=1)

            data["campaigns"].append({
                "id": campaign_id,
                "campaign_code": f"CMP-{campaign_id:03}",
                "name": f"{year} Q{quarter + 1} Retail Campaign",
                "channel": campaign_channels[(campaign_id - 1) % len(campaign_channels)],
                "start_date": start,
                "end_date": end,
                "budget": money(rng.randint(100_000, 2_000_000)),
                "status": "completed" if end < DATA_END else "active",
            })
            campaign_id += 1

    campaigns = data["campaigns"]

    # ---------------------------------------------------------
    # ---------------------------------------------------------
    # Inventory opening stock. Final balances come from ledger.
    # ---------------------------------------------------------
    movement_id = 1
    opening_stock = {}

    for warehouse_id in range(1, 9):
        for product_id in range(1, 81):
            on_hand = rng.randint(0, 300)
            opening_stock[(warehouse_id, product_id)] = on_hand

            if on_hand:
                data["inventory_movements"].append({
                    "id": movement_id,
                    "warehouse_id": warehouse_id,
                    "product_id": product_id,
                    "movement_type": "opening_stock",
                    "quantity": on_hand,
                    "reference_type": "seed",
                    "reference_id": f"OPEN-{warehouse_id}-{product_id}",
                    "occurred_at": dt(date(2024, 1, 1)),
                })
                movement_id += 1
    # Orders, items, payments, shipments and returns
    # ---------------------------------------------------------
    item_id = 1
    payment_id = 1
    shipment_id = 1
    return_id = 1
    return_item_id = 1

    customer_ids = list(range(1, 2001))
    warehouse_ids = list(range(1, 9))
    product_ids = list(products)

    for order_id in range(1, ORDER_COUNT + 1):
        order_date = between(rng, date(2024, 1, 1), DATA_END)
        customer_id = rng.choice(customer_ids)
        warehouse_id = rng.choice(warehouse_ids)

        matching_campaigns = [
            campaign for campaign in campaigns
            if campaign["start_date"] <= order_date <= campaign["end_date"]
        ]
        campaign = rng.choice(matching_campaigns) if rng.random() < 0.42 else None

        chosen_products = rng.sample(product_ids, rng.randint(1, 4))
        order_items = []
        subtotal = Decimal("0.00")
        total_discount = Decimal("0.00")

        for product_id in chosen_products:
            product = products[product_id]
            quantity = rng.randint(1, 3)
            unit_price = product["list_price"]
            unit_cost = product["unit_cost"]

            gross = money(unit_price * quantity)
            discount_rate = Decimal(str(rng.choice([0, 0, 0.03, 0.05, 0.10, 0.15])))
            discount = money(gross * discount_rate)
            line_total = gross - discount

            order_items.append({
                "id": item_id,
                "order_id": order_id,
                "product_id": product_id,
                "quantity": quantity,
                "unit_price": unit_price,
                "unit_cost": unit_cost,
                "discount_amount": discount,
                "line_total": line_total,
            })
            item_id += 1

            subtotal += gross
            total_discount += discount

        subtotal = money(subtotal)
        total_discount = money(total_discount)
        taxable_amount = subtotal - total_discount
        tax_rate = Decimal(str(rng.choice([0.05, 0.12, 0.18])))
        tax = money(taxable_amount * tax_rate)
        shipping = money(rng.choice([0, 0, 49, 79, 99, 149]))
        total = money(taxable_amount + tax + shipping)

        status = weighted(rng, [
            ("delivered", 76),
            ("shipped", 9),
            ("processing", 7),
            ("cancelled", 5),
            ("pending", 3),
        ])

        order_number = f"ORD-{order_id:07}"

        data["orders"].append({
            "id": order_id,
            "order_number": order_number,
            "customer_id": customer_id,
            "warehouse_id": warehouse_id,
            "campaign_id": campaign["id"] if campaign else None,
            "order_date": dt(order_date, rng.randint(8, 21)),
            "status": status,
            "currency": "INR",
            "subtotal": subtotal,
            "discount_amount": total_discount,
            "tax_amount": tax,
            "shipping_amount": shipping,
            "total_amount": total,
        })

        data["order_items"].extend(order_items)

        is_cancelled = status == "cancelled"
        payment_status = "failed" if is_cancelled else (
            "pending" if status == "pending" else "paid"
        )

        data["payments"].append({
            "id": payment_id,
            "order_id": order_id,
            "payment_reference": f"PAY-{order_id:07}",
            "method": rng.choice([
                "upi", "card", "net_banking", "wallet", "cod",
            ]),
            "status": payment_status,
            "amount": Decimal("0.00") if is_cancelled else total,
            "currency": "INR",
            "paid_at": (
                dt(min(order_date + timedelta(days=1), DATA_END))
                if payment_status == "paid" else None
            ),
        })
        payment_id += 1

        # Shipments are created for shipped and delivered orders.
        if status in ("shipped", "delivered"):
            shipped_date = order_date + timedelta(days=min(rng.randint(1, 3), (DATA_END - order_date).days))
            delivered_date = (
                shipped_date + timedelta(days=min(rng.randint(2, 8), (DATA_END - shipped_date).days))
                if status == "delivered" else None
            )

            data["shipments"].append({
                "id": shipment_id,
                "order_id": order_id,
                "warehouse_id": warehouse_id,
                "tracking_number": f"TRK-{order_id:08}",
                "carrier": rng.choice([
                    "BlueDart", "Delhivery", "DTDC",
                    "India Post", "Ecom Express",
                ]),
                "status": status,
                "shipped_at": dt(shipped_date),
                "delivered_at": dt(delivered_date) if delivered_date else None,
                "shipping_cost": money(rng.randint(35, 180)),
            })
            shipment_id += 1

        # Returns are limited to delivered orders and valid dates.
        if status == "delivered":
            remaining_return_days = (DATA_END - delivered_date).days - 4
            if remaining_return_days > 0 and rng.random() < 0.085:
                request_date = delivered_date + timedelta(
                    days=rng.randint(1, min(25, remaining_return_days))
                )
                return_status = weighted(rng, [
                    ("refunded", 65),
                    ("received", 15),
                    ("approved", 12),
                    ("rejected", 8),
                ])

                return_amount = Decimal("0.00")
                return_rows = []

                if return_status != "rejected":
                    selected_items = rng.sample(
                        order_items, rng.randint(1, len(order_items))
                    )

                    for order_item in selected_items:
                        returned_quantity = rng.randint(
                            1, order_item["quantity"]
                        )
                        per_unit_net = (
                            order_item["line_total"]
                            / order_item["quantity"]
                        )
                        refund = money(per_unit_net * returned_quantity)
                        return_amount += refund

                        return_rows.append({
                            "id": return_item_id,
                            "return_id": return_id,
                            "order_item_id": order_item["id"],
                            "quantity": returned_quantity,
                            "refund_amount": refund,
                        })
                        return_item_id += 1

                return_amount = money(return_amount)

                data["returns"].append({
                    "id": return_id,
                    "return_number": f"RET-{return_id:07}",
                    "order_id": order_id,
                    "customer_id": customer_id,
                    "status": return_status,
                    "reason": rng.choice([
                        "Damaged item", "Wrong item",
                        "Not as described", "Changed mind",
                        "Quality issue", "Size issue",
                    ]),
                    "requested_at": dt(request_date),
                    "approved_at": (
                        dt(request_date + timedelta(days=1))
                        if return_status != "rejected" else None
                    ),
                    "received_at": (
                        dt(request_date + timedelta(days=4))
                        if return_status in ("received", "refunded") else None
                    ),
                    "refund_amount": return_amount,
                })

                data["return_items"].extend(return_rows)
                return_id += 1

    _build_inventory_ledger(data, opening_stock, rng)
    return data


def _build_inventory_ledger(data, opening_stock, rng):
    """Build stock movements and derive final balances from the ledger."""

    orders = {row["id"]: row for row in data["orders"]}
    returns = {row["id"]: row for row in data["returns"]}
    shipments = {row["order_id"]: row for row in data["shipments"]}

    items_by_order = {}
    items_by_id = {}

    for item in data["order_items"]:
        items_by_order.setdefault(item["order_id"], []).append(item)
        items_by_id[item["id"]] = item

    events = []

    # A sale movement is recorded when an order is shipped.
    for order_id, order in orders.items():
        if order["status"] not in ("shipped", "delivered"):
            continue

        shipment = shipments.get(order_id)
        if shipment is None:
            raise ValueError(
                f"Fulfilled order {order_id} has no shipment."
            )

        for item in items_by_order.get(order_id, []):
            events.append((
                shipment["shipped_at"],
                0,
                item["id"],
                "sale",
                order["warehouse_id"],
                item["product_id"],
                item["quantity"],
                order["order_number"],
            ))

    # Only physically received returns restore warehouse stock.
    for return_item in data["return_items"]:
        return_record = returns[return_item["return_id"]]

        if return_record["status"] not in ("received", "refunded"):
            continue

        if return_record["received_at"] is None:
            raise ValueError(
                f"Received return {return_record['id']} has no received_at."
            )

        order = orders[return_record["order_id"]]
        item = items_by_id[return_item["order_item_id"]]

        events.append((
            return_record["received_at"],
            1,
            return_item["id"],
            "customer_return",
            order["warehouse_id"],
            item["product_id"],
            return_item["quantity"],
            return_record["return_number"],
        ))

    # Stable ordering makes movements deterministic.
    events.sort(key=lambda event: (event[0], event[1], event[2]))

    stock = dict(opening_stock)

    movement_id = max(
        (row["id"] for row in data["inventory_movements"]),
        default=0,
    ) + 1

    for (
        occurred_at,
        _priority,
        _event_id,
        event_type,
        warehouse_id,
        product_id,
        quantity,
        reference_id,
    ) in events:

        key = (warehouse_id, product_id)

        if event_type == "sale":
            # Replenish before dispatch if opening stock is insufficient.
            if stock[key] < quantity:
                replenishment = max(100, quantity - stock[key])

                data["inventory_movements"].append({
                    "id": movement_id,
                    "warehouse_id": warehouse_id,
                    "product_id": product_id,
                    "movement_type": "replenishment",
                    "quantity": replenishment,
                    "reference_type": "purchase_order",
                    "reference_id": f"RESTOCK-{movement_id:08}",
                    "occurred_at": occurred_at,
                })

                movement_id += 1
                stock[key] += replenishment

            movement_quantity = -quantity
            movement_type = "sale"
            reference_type = "order"

        else:
            movement_quantity = quantity
            movement_type = "customer_return"
            reference_type = "return"

        data["inventory_movements"].append({
            "id": movement_id,
            "warehouse_id": warehouse_id,
            "product_id": product_id,
            "movement_type": movement_type,
            "quantity": movement_quantity,
            "reference_type": reference_type,
            "reference_id": reference_id,
            "occurred_at": occurred_at,
        })

        movement_id += 1
        stock[key] += movement_quantity

    # Final balances are derived from the complete movement history.
    balance_id = 1

    for warehouse_id in range(1, 9):
        for product_id in range(1, 81):
            on_hand = stock[(warehouse_id, product_id)]
            reserved = rng.randint(0, min(on_hand, 20))

            data["inventory_balances"].append({
                "id": balance_id,
                "warehouse_id": warehouse_id,
                "product_id": product_id,
                "quantity_on_hand": on_hand,
                "quantity_reserved": reserved,
                "reorder_level": rng.randint(10, 50),
            })

            balance_id += 1


def validate_data(data):
    expected = {
        "customers": 2000,
        "categories": 25,
        "suppliers": 20,
        "products": 80,
        "warehouses": 8,
        "campaigns": 12,
        "orders": ORDER_COUNT,
        "inventory_balances": 640,
    }

    for table_name, expected_count in expected.items():
        actual = len(data[table_name])
        if actual != expected_count:
            raise ValueError(
                f"{table_name}: expected {expected_count}, got {actual}"
            )

    order_ids = {row["id"] for row in data["orders"]}
    item_ids = {row["id"] for row in data["order_items"]}
    return_ids = {row["id"] for row in data["returns"]}

    if len(item_ids) != len(data["order_items"]):
        raise ValueError("Duplicate order item IDs detected.")

    for row in data["order_items"]:
        if row["order_id"] not in order_ids:
            raise ValueError("Order item references a missing order.")

    for row in data["return_items"]:
        if row["return_id"] not in return_ids:
            raise ValueError("Return item references a missing return.")

    # Validate inventory ledger and final balance reconciliation.
    balances_by_key = {
        (row["warehouse_id"], row["product_id"]): row
        for row in data["inventory_balances"]
    }

    if len(balances_by_key) != 640:
        raise ValueError("Expected 640 unique inventory balances.")

    movement_ids = [
        row["id"] for row in data["inventory_movements"]
    ]

    if len(movement_ids) != len(set(movement_ids)):
        raise ValueError("Duplicate inventory movement IDs detected.")

    movements_by_key = {}

    for movement in data["inventory_movements"]:
        key = (movement["warehouse_id"], movement["product_id"])
        movements_by_key.setdefault(key, []).append(movement)

    for key, balance in balances_by_key.items():
        running_stock = 0

        movements = sorted(
            movements_by_key.get(key, []),
            key=lambda row: row["occurred_at"],
        )

        for movement in movements:
            running_stock += movement["quantity"]

            if running_stock < 0:
                raise ValueError(
                    f"Negative running inventory for warehouse/product {key}."
                )

        if running_stock != balance["quantity_on_hand"]:
            raise ValueError(
                f"Inventory ledger mismatch for {key}: "
                f"ledger={running_stock}, "
                f"balance={balance['quantity_on_hand']}."
            )

    orders_by_id = {
        row["id"]: row for row in data["orders"]
    }

    items_by_order = {}

    for item in data["order_items"]:
        items_by_order.setdefault(item["order_id"], []).append(item)

    expected_sales = sum(
        len(items_by_order.get(order_id, []))
        for order_id, order in orders_by_id.items()
        if order["status"] in ("shipped", "delivered")
    )

    actual_sales = sum(
        1 for row in data["inventory_movements"]
        if row["movement_type"] == "sale"
    )

    if actual_sales != expected_sales:
        raise ValueError(
            f"Sales movement mismatch: expected {expected_sales}, "
            f"found {actual_sales}."
        )

    returns_by_id = {
        row["id"]: row for row in data["returns"]
    }

    expected_returns = sum(
        1 for row in data["return_items"]
        if returns_by_id[row["return_id"]]["status"]
        in ("received", "refunded")
    )

    actual_returns = sum(
        1 for row in data["inventory_movements"]
        if row["movement_type"] == "customer_return"
    )

    if actual_returns != expected_returns:
        raise ValueError(
            f"Return movement mismatch: expected {expected_returns}, "
            f"found {actual_returns}."
        )
    for row in data["inventory_balances"]:
        if row["quantity_reserved"] > row["quantity_on_hand"]:
            raise ValueError("Inventory reservation exceeds available stock.")

    return_items_by_id = {}
    for item in data["return_items"]:
        return_items_by_id.setdefault(item["return_id"], []).append(item)

    valid_return_statuses = {"refunded", "received", "approved", "rejected"}

    for row in data["returns"]:
        if row["status"] not in valid_return_statuses:
            raise ValueError("Invalid return status.")

        expected_refund = money(sum(
            (
                item["refund_amount"]
                for item in return_items_by_id.get(row["id"], [])
            ),
            Decimal("0.00"),
        ))

        if expected_refund != row["refund_amount"]:
            raise ValueError("Return refund reconciliation failed.")

        if row["status"] == "rejected" and row["refund_amount"] != Decimal("0.00"):
            raise ValueError("Rejected returns cannot have a refund amount.")

    for row in data["orders"]:
        expected_total = money(
            row["subtotal"]
            - row["discount_amount"]
            + row["tax_amount"]
            + row["shipping_amount"]
        )
        if expected_total != row["total_amount"]:
            raise ValueError("Order financial reconciliation failed.")

    for row in data["order_items"]:
        expected_total = money(
            row["quantity"] * row["unit_price"]
            - row["discount_amount"]
        )
        if expected_total != row["line_total"]:
            raise ValueError("Order item financial reconciliation failed.")


def print_summary(data):
    print("\n========== SYNTHETIC DATASET DRY RUN ==========")
    print(f"Random seed: {SEED}")
    print(f"Order target: {ORDER_COUNT:,}")
    print("\nTable row counts:")

    for table_name in sorted(data):
        print(f"  {table_name:<24} {len(data[table_name]):>10,}")

    gross_merchandise = sum(
        (row["subtotal"] for row in data["orders"]),
        Decimal("0.00"),
    )
    discounts = sum(
        (row["discount_amount"] for row in data["orders"]),
        Decimal("0.00"),
    )
    net_merchandise = money(gross_merchandise - discounts)

    refunds_issued = money(sum(
        (
            row["refund_amount"]
            for row in data["returns"]
            if row["status"] == "refunded"
        ),
        Decimal("0.00"),
    ))
    pending_return_value = money(sum(
        (
            row["refund_amount"]
            for row in data["returns"]
            if row["status"] in ("approved", "received")
        ),
        Decimal("0.00"),
    ))
    net_revenue_after_refunds = money(
        net_merchandise - refunds_issued
    )

    gross_profit = money(sum(
        (
            row["line_total"]
            - money(row["quantity"] * row["unit_cost"])
            for row in data["order_items"]
        ),
        Decimal("0.00"),
    ))

    print("\n========== FINANCIAL SANITY CHECK ==========")
    print(f"Gross merchandise value:       INR {money(gross_merchandise):,.2f}")
    print(f"Discounts:                      INR {money(discounts):,.2f}")
    print(f"Net merchandise revenue:       INR {net_merchandise:,.2f}")
    print(f"Refunds issued:                 INR {refunds_issued:,.2f}")
    print(f"Approved/received return value: INR {pending_return_value:,.2f}")
    print(f"Revenue after refunds:          INR {net_revenue_after_refunds:,.2f}")
    print(
        f"Gross profit estimate before returns/expenses: "
        f"INR {gross_profit:,.2f}"
    )
    print("\nAll generated records passed local validation.")
    print("No database writes were performed.")


def apply_data(data):
    if settings.APP_ENV != "development":
        raise RuntimeError("Seeding is permitted only in development.")

    database_url = settings.DATABASE_URL
    if not database_url:
        raise RuntimeError("DATABASE_URL is required when using --apply.")

    try:
        parsed = urlsplit(database_url)
        database_port = parsed.port
    except ValueError as error:
        raise RuntimeError("Invalid PostgreSQL connection configuration.") from error

    if (
        parsed.scheme != "postgresql+psycopg"
        or parsed.hostname != "postgres"
        or database_port != 5432
        or parsed.path != "/orchestrai_business"
        or parsed.username != "orchestrai_app"
        or parsed.password is None
    ):
        raise RuntimeError(
            "Seeding is restricted to the local Docker Compose "
            "orchestrai_business database using orchestrai_app."
        )

    engine = create_engine(database_url, pool_pre_ping=True)

    insertion_order = [
        "categories",
        "suppliers",
        "warehouses",
        "customers",
        "campaigns",
        "products",
        "inventory_balances",
        "inventory_movements",
        "orders",
        "order_items",
        "payments",
        "shipments",
        "returns",
        "return_items",
    ]

    try:
        with engine.begin() as connection:
            # Refuse to mix synthetic data with existing application data.
            existing = {}
            for table_name in insertion_order:
                table = TABLES[table_name]
                count = connection.execute(
                    select(func.count()).select_from(table)
                ).scalar_one()
                existing[table_name] = count

            populated = {
                name: count for name, count in existing.items() if count
            }
            if populated:
                raise RuntimeError(
                    "Database is not empty. No data inserted. "
                    f"Existing application rows: {populated}"
                )

            for table_name in insertion_order:
                rows = data[table_name]
                if rows:
                    connection.execute(TABLES[table_name].insert(), rows)
                print(f"Inserted {table_name}: {len(rows):,}")

            # Advance PostgreSQL ID sequences after explicit ID insertion.
            # setval() is non-transactional; a rollback may leave harmless gaps.
            for table_name in insertion_order:
                table = TABLES[table_name]

                sequence_name = connection.execute(
                    select(
                        func.pg_get_serial_sequence(
                            f"public.{table_name}",
                            "id",
                        )
                    )
                ).scalar_one()

                max_id = connection.execute(
                    select(func.max(table.c.id))
                ).scalar_one()

                if sequence_name and max_id is not None:
                    connection.execute(
                        text(
                            "SELECT setval("
                            "CAST(:sequence_name AS regclass), "
                            ":max_id, true)"
                        ),
                        {
                            "sequence_name": sequence_name,
                            "max_id": max_id,
                        },
                    )

            # Verify inserted order count inside the same transaction.
            actual_orders = connection.execute(
                select(func.count()).select_from(TABLES["orders"])
            ).scalar_one()

            if actual_orders != ORDER_COUNT:
                raise RuntimeError(
                    f"Expected {ORDER_COUNT} orders; found {actual_orders}."
                )

        print("\nSynthetic dataset committed successfully.")

    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(
        description="Generate deterministic ORCHESTRAI retail data."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Insert data into an empty PostgreSQL database.",
    )
    parser.add_argument(
        "--confirm-seed",
        action="store_true",
        help="Explicitly confirm synthetic data insertion.",
    )
    args = parser.parse_args()

    if args.apply and not args.confirm_seed:
        parser.error("--apply also requires --confirm-seed.")

    if args.apply and settings.APP_ENV != "development":
        parser.error("Seeding is permitted only when APP_ENV=development.")

    data = generate()
    validate_data(data)
    print_summary(data)

    if args.apply:
        print("\nDatabase insertion explicitly requested.")
        apply_data(data)
    else:
        print("\nDRY RUN ONLY. Use --apply to insert into PostgreSQL.")


if __name__ == "__main__":
    main()
