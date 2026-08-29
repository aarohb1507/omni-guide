"""Unit tests for OmniGuide core models and schemas."""

import pytest
from datetime import datetime, timedelta
from omniguide.models import (
    Order,
    OrderStatus,
    RefundStatus,
    Item,
    ShippingDetails,
    Ticket,
    TicketStatus,
    Message,
    MessageRole,
    UserIntent,
    LLMIntentExtraction,
    EscalationReason,
    AgentResponse,
)


def test_item_creation():
    """Test Item model instantiation."""
    item = Item(sku="SKU-TEST", name="Test Product", quantity=2, price=50.0)
    assert item.sku == "SKU-TEST"
    assert item.quantity == 2
    assert item.price == 50.0


def test_shipping_details_creation():
    """Test ShippingDetails model."""
    shipping = ShippingDetails(
        carrier="FedEx",
        tracking_number="FX-123",
        status="in_transit",
        address="123 Main St",
    )
    assert shipping.carrier == "FedEx"
    assert shipping.status == "in_transit"


def test_order_creation():
    """Test Order model with items and shipping."""
    items = [Item(sku="SKU-1", name="Product 1", quantity=1, price=100.0)]
    shipping = ShippingDetails(
        carrier="UPS",
        tracking_number="UPS-456",
        status="delivered",
        address="456 Oak Ave",
    )
    order = Order(
        order_id="ORDER-001",
        customer_id="CUST-001",
        items=items,
        status=OrderStatus.DELIVERED,
        total_amount=100.0,
        shipping=shipping,
        created_at=datetime.utcnow(),
    )
    assert order.order_id == "ORDER-001"
    assert len(order.items) == 1
    assert order.refund_status == RefundStatus.NONE
    assert order.refunded_amount == 0.0


def test_ticket_creation():
    """Test Ticket model with empty messages."""
    ticket = Ticket(ticket_id="TICK-001", customer_id="CUST-001")
    assert ticket.ticket_id == "TICK-001"
    assert ticket.status == TicketStatus.OPEN
    assert len(ticket.messages) == 0
    assert ticket.escalated_to_human is False


def test_message_creation():
    """Test Message model."""
    msg = Message(role=MessageRole.USER, content="Hello, I need help")
    assert msg.role == MessageRole.USER
    assert msg.content == "Hello, I need help"
    assert isinstance(msg.timestamp, datetime)


def test_llm_intent_extraction():
    """Test LLMIntentExtraction structured output model."""
    intent = LLMIntentExtraction(
        primary_intent=UserIntent.REQUEST_RETURN,
        confidence=0.95,
        order_id="ORDER-123",
        sku="SKU-PHONE",
        reason="Item is defective",
        explanation="User clearly stated they want to return a defective phone",
    )
    assert intent.primary_intent == UserIntent.REQUEST_RETURN
    assert intent.confidence == 0.95
    assert 0.0 <= intent.confidence <= 1.0


def test_agent_response_creation():
    """Test AgentResponse model."""
    response = AgentResponse(
        ticket_id="TICK-001",
        message="Your order has been processed",
        escalated=False,
        actions_taken=["cancel_order", "send_confirmation"],
    )
    assert response.ticket_id == "TICK-001"
    assert response.escalated is False
    assert len(response.actions_taken) == 2


def test_order_refund_tracking():
    """Test refund state transitions on Order."""
    order = Order(
        order_id="ORDER-002",
        customer_id="CUST-002",
        items=[Item(sku="SKU-X", name="Item X", quantity=1, price=75.0)],
        status=OrderStatus.DELIVERED,
        total_amount=75.0,
        shipping=ShippingDetails(
            carrier="USPS",
            tracking_number="USPS-789",
            status="delivered",
            address="789 Pine Rd",
        ),
        created_at=datetime.utcnow(),
    )
    assert order.refund_status == RefundStatus.NONE
    assert order.refunded_amount == 0.0

    # Simulate approval
    order.refund_status = RefundStatus.APPROVED
    order.refunded_amount = 75.0
    assert order.refund_status == RefundStatus.APPROVED
    assert order.refunded_amount == 75.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
