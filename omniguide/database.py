"""In-memory database and seed data for OmniGuide, simulating an e-commerce backend."""

import threading
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from omniguide.models import Order, OrderStatus, RefundStatus, Item, ShippingDetails, Ticket, TicketStatus


class Database:
    """Thread-safe, stateful in-memory database to simulate standard e-commerce state store."""

    def __init__(self):
        self._lock = threading.Lock()
        self.orders: Dict[str, Order] = {}
        self.tickets: Dict[str, Ticket] = {}
        self.idempotency_store: Dict[str, str] = {}  # key -> result_json or status
        self.reset_db()

    def reset_db(self):
        """Resets the database to a clean seed state for reproducible testing and evaluation."""
        with self._lock:
            self.orders.clear()
            self.tickets.clear()
            self.idempotency_store.clear()

            # Seed Orders
            now = datetime.utcnow()

            # ORDER-101: Placed & Cancelable, total = $45.00
            self.orders["ORDER-101"] = Order(
                order_id="ORDER-101",
                customer_id="CUST-001",
                items=[Item(sku="SKU-PHONE-CASE", name="Silicone Phone Case", quantity=1, price=45.00)],
                status=OrderStatus.PLACED,
                total_amount=45.00,
                shipping=ShippingDetails(
                    carrier="FedEx",
                    tracking_number="FX-10101",
                    status="pending",
                    address="123 Main St, New York, NY 10001",
                ),
                created_at=now - timedelta(hours=2),
            )

            # ORDER-102: Shipped & In Transit, total = $89.00
            self.orders["ORDER-102"] = Order(
                order_id="ORDER-102",
                customer_id="CUST-001",
                items=[Item(sku="SKU-CHARGER", name="USB-C Fast Charger", quantity=2, price=44.50)],
                status=OrderStatus.SHIPPED,
                total_amount=89.00,
                shipping=ShippingDetails(
                    carrier="UPS",
                    tracking_number="1Z-999AA",
                    status="in_transit",
                    estimated_delivery=now + timedelta(days=2),
                    address="123 Main St, New York, NY 10001",
                ),
                created_at=now - timedelta(days=2),
            )

            # ORDER-103: Delivered, within 30-day return window, total = $29.99
            self.orders["ORDER-103"] = Order(
                order_id="ORDER-103",
                customer_id="CUST-001",
                items=[Item(sku="SKU-CABLE", name="Braided USB-C Cable", quantity=1, price=29.99)],
                status=OrderStatus.DELIVERED,
                total_amount=29.99,
                shipping=ShippingDetails(
                    carrier="USPS",
                    tracking_number="USPS-8888",
                    status="delivered",
                    estimated_delivery=now - timedelta(days=5),
                    actual_delivery=now - timedelta(days=5),
                    address="123 Main St, New York, NY 10001",
                ),
                created_at=now - timedelta(days=7),
            )

            # ORDER-104: Delivered, outside the 30-day return window (expired), total = $50.00
            self.orders["ORDER-104"] = Order(
                order_id="ORDER-104",
                customer_id="CUST-001",
                items=[Item(sku="SKU-EARBUDS", name="Wireless Earbuds Lite", quantity=1, price=50.00)],
                status=OrderStatus.DELIVERED,
                total_amount=50.00,
                shipping=ShippingDetails(
                    carrier="FedEx",
                    tracking_number="FX-40404",
                    status="delivered",
                    estimated_delivery=now - timedelta(days=40),
                    actual_delivery=now - timedelta(days=40),
                    address="123 Main St, New York, NY 10001",
                ),
                created_at=now - timedelta(days=42),
            )

            # ORDER-105: Delivered, exceeds $100 refund limit ($250.00)
            self.orders["ORDER-105"] = Order(
                order_id="ORDER-105",
                customer_id="CUST-002",
                items=[Item(sku="SKU-HEADPHONES", name="Noise Cancelling Headphones", quantity=1, price=250.00)],
                status=OrderStatus.DELIVERED,
                total_amount=250.00,
                shipping=ShippingDetails(
                    carrier="DHL",
                    tracking_number="DHL-555",
                    status="delivered",
                    estimated_delivery=now - timedelta(days=3),
                    actual_delivery=now - timedelta(days=3),
                    address="456 Oak Ave, San Francisco, CA 94102",
                ),
                created_at=now - timedelta(days=5),
            )

            # ORDER-106: Already Cancelled
            self.orders["ORDER-106"] = Order(
                order_id="ORDER-106",
                customer_id="CUST-001",
                items=[Item(sku="SKU-MUG", name="Developer Coffee Mug", quantity=1, price=15.00)],
                status=OrderStatus.CANCELLED,
                total_amount=15.00,
                shipping=ShippingDetails(
                    carrier="USPS",
                    tracking_number="USPS-CAN",
                    status="pending",
                    address="123 Main St, New York, NY 10001",
                ),
                created_at=now - timedelta(days=10),
            )

    def get_order(self, order_id: str) -> Optional[Order]:
        """Retrieve order by ID."""
        with self._lock:
            return self.orders.get(order_id)

    def update_order(self, order: Order) -> Order:
        """Update order state."""
        with self._lock:
            self.orders[order.order_id] = order
            return order

    def get_ticket(self, ticket_id: str) -> Optional[Ticket]:
        """Retrieve ticket by ID."""
        with self._lock:
            return self.tickets.get(ticket_id)

    def save_ticket(self, ticket: Ticket) -> Ticket:
        """Save/update ticket state."""
        with self._lock:
            ticket.updated_at = datetime.utcnow()
            self.tickets[ticket.ticket_id] = ticket
            return ticket

    def list_tickets(self) -> List[Ticket]:
        """List all tickets."""
        with self._lock:
            return list(self.tickets.values())

    def check_and_register_idempotency(self, key: str, operation_name: str) -> Optional[str]:
        """
        Check if an idempotency key has been used.
        If it has, return the saved result.
        If not, save the marker as in_progress and return None.
        """
        with self._lock:
            if key in self.idempotency_store:
                return self.idempotency_store[key]
            self.idempotency_store[key] = f"in_progress:{operation_name}"
            return None

    def finalize_idempotency(self, key: str, result: str):
        """Set the final result for an idempotency key."""
        with self._lock:
            self.idempotency_store[key] = result


# Global DB instance
db = Database()
