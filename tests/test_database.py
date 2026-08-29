"""Unit tests for OmniGuide database layer."""

import pytest
from datetime import datetime, timedelta
from omniguide.database import Database
from omniguide.models import (
    Order,
    OrderStatus,
    RefundStatus,
    Item,
    ShippingDetails,
    Ticket,
    TicketStatus,
)


@pytest.fixture
def db():
    """Create a fresh database instance for each test."""
    database = Database()
    return database


def test_database_initialization(db):
    """Test that database initializes with seed data."""
    assert len(db.orders) > 0
    assert "ORDER-101" in db.orders
    assert "ORDER-102" in db.orders


def test_get_order(db):
    """Test retrieving an order by ID."""
    order = db.get_order("ORDER-101")
    assert order is not None
    assert order.order_id == "ORDER-101"
    assert order.customer_id == "CUST-001"


def test_get_order_not_found(db):
    """Test retrieving non-existent order returns None."""
    order = db.get_order("ORDER-999")
    assert order is None


def test_update_order(db):
    """Test updating order state."""
    order = db.get_order("ORDER-101")
    original_status = order.status
    order.status = OrderStatus.CANCELLED
    db.update_order(order)

    updated_order = db.get_order("ORDER-101")
    assert updated_order.status == OrderStatus.CANCELLED
    assert updated_order.status != original_status


def test_save_and_retrieve_ticket(db):
    """Test creating and retrieving a ticket."""
    ticket = Ticket(ticket_id="TICK-TEST", customer_id="CUST-TEST")
    db.save_ticket(ticket)

    retrieved = db.get_ticket("TICK-TEST")
    assert retrieved is not None
    assert retrieved.ticket_id == "TICK-TEST"
    assert retrieved.customer_id == "CUST-TEST"


def test_list_tickets(db):
    """Test listing all tickets."""
    ticket1 = Ticket(ticket_id="TICK-A", customer_id="CUST-A")
    ticket2 = Ticket(ticket_id="TICK-B", customer_id="CUST-B")
    db.save_ticket(ticket1)
    db.save_ticket(ticket2)

    tickets = db.list_tickets()
    assert len(tickets) >= 2
    ticket_ids = {t.ticket_id for t in tickets}
    assert "TICK-A" in ticket_ids
    assert "TICK-B" in ticket_ids


def test_idempotency_key_registration(db):
    """Test idempotency key check and registration."""
    key = "test-key-001"
    
    # First call should return None (not registered)
    result = db.check_and_register_idempotency(key, "test_operation")
    assert result is None
    
    # Finalize with a result
    db.finalize_idempotency(key, '{"status": "success"}')
    
    # Second call should return the saved result
    result = db.check_and_register_idempotency(key, "test_operation")
    assert result == '{"status": "success"}'


def test_idempotency_in_progress_marker(db):
    """Test that in_progress state is detectable."""
    key = "test-key-002"
    
    # Register key
    db.check_and_register_idempotency(key, "long_operation")
    
    # Check that it's marked as in_progress
    result = db.check_and_register_idempotency(key, "long_operation")
    assert result.startswith("in_progress")


def test_reset_db(db):
    """Test database reset functionality."""
    # Modify state
    order = db.get_order("ORDER-101")
    order.status = OrderStatus.CANCELLED
    db.update_order(order)
    
    ticket = Ticket(ticket_id="TICK-MOD", customer_id="CUST-001")
    db.save_ticket(ticket)
    
    # Reset
    db.reset_db()
    
    # Verify reset
    reset_order = db.get_order("ORDER-101")
    assert reset_order.status == OrderStatus.PLACED  # Back to original seed state
    assert db.get_ticket("TICK-MOD") is None  # Custom tickets cleared


def test_thread_safe_operations(db):
    """Test that database operations are thread-safe."""
    import threading
    
    results = []
    
    def update_order():
        order = db.get_order("ORDER-101")
        order.status = OrderStatus.SHIPPED
        db.update_order(order)
        results.append(True)
    
    threads = [threading.Thread(target=update_order) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    
    # All threads should have completed without errors
    assert len(results) == 5


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
