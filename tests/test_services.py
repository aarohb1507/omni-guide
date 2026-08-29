"""Unit tests for OmniGuide business services."""

import pytest
import json
from datetime import datetime, timedelta
from omniguide.database import Database, db as global_db
from omniguide.config import settings
from omniguide.services import OrderService, BusinessValidationError, EscalationEngine
from omniguide.models import (
    Order,
    OrderStatus,
    RefundStatus,
    Ticket,
    TicketStatus,
    Message,
    MessageRole,
    EscalationReason,
    UserIntent,
    LLMIntentExtraction,
)


@pytest.fixture(autouse=True)
def reset_database():
    """Reset database before each test."""
    global_db.reset_db()
    yield
    global_db.reset_db()


class TestOrderServiceCancel:
    """Test order cancellation business logic."""

    def test_cancel_placed_order_success(self):
        """Test successful cancellation of order in PLACED status."""
        order = global_db.get_order("ORDER-101")
        assert order.status == OrderStatus.PLACED
        
        result = OrderService.cancel_order("ORDER-101", "cancel_101_v1")
        assert result["success"] is True
        assert "successfully cancelled" in result["message"]
        
        updated = global_db.get_order("ORDER-101")
        assert updated.status == OrderStatus.CANCELLED

    def test_cancel_already_cancelled_order_idempotent(self):
        """Test that cancelling already-cancelled order succeeds (idempotency)."""
        # First cancellation
        OrderService.cancel_order("ORDER-101", "key1")
        
        # Second cancellation with same key
        result = OrderService.cancel_order("ORDER-101", "key1")
        assert result["success"] is True
        assert "already cancelled" in result["message"]

    def test_cancel_shipped_order_fails(self):
        """Test that cancelling shipped order raises BusinessValidationError."""
        with pytest.raises(BusinessValidationError) as exc_info:
            OrderService.cancel_order("ORDER-102", "cancel_102")
        
        assert "cannot be cancelled" in str(exc_info.value.message)
        assert exc_info.value.requires_escalation is False

    def test_cancel_nonexistent_order_fails(self):
        """Test that cancelling non-existent order raises BusinessValidationError."""
        with pytest.raises(BusinessValidationError):
            OrderService.cancel_order("ORDER-999", "cancel_999")


class TestOrderServiceReturn:
    """Test return request business logic."""

    def test_request_return_auto_approved(self):
        """Test auto-approval of return for low-value item within window."""
        # ORDER-103: Delivered within 30 days, $29.99
        result = OrderService.request_return("ORDER-103", "SKU-CABLE", "defective", "return_103_v1")
        assert result["success"] is True
        assert result["refund_status"] == RefundStatus.APPROVED.value
        assert result["requires_escalation"] is False
        
        order = global_db.get_order("ORDER-103")
        assert order.status == OrderStatus.RETURNED
        assert order.refund_status == RefundStatus.APPROVED

    def test_request_return_high_value_escalates(self):
        """Test that high-value return ($250) escalates to human."""
        # ORDER-105: $250 item, exceeds limit
        result = OrderService.request_return("ORDER-105", "SKU-HEADPHONES", "not working", "return_105_v1")
        assert result["success"] is True
        assert result["requires_escalation"] is True
        assert result["reason"] == EscalationReason.REFUND_LIMIT_EXCEEDED

    def test_request_return_outside_window_escalates(self):
        """Test that return outside 30-day window escalates."""
        # ORDER-104: Delivered > 30 days ago
        with pytest.raises(BusinessValidationError) as exc_info:
            OrderService.request_return("ORDER-104", "SKU-EARBUDS", "changed mind", "return_104_v1")
        
        assert exc_info.value.requires_escalation is True
        assert exc_info.value.reason == EscalationReason.EXPIRED_RETURN_WINDOW

    def test_request_return_wrong_sku_fails(self):
        """Test that return with non-existent SKU fails."""
        with pytest.raises(BusinessValidationError) as exc_info:
            OrderService.request_return("ORDER-103", "SKU-INVALID", "reason", "return_invalid_v1")
        
        assert "not part of Order" in str(exc_info.value.message)

    def test_request_return_non_delivered_order_fails(self):
        """Test that return on non-delivered order fails."""
        # ORDER-101 is in PLACED status
        with pytest.raises(BusinessValidationError) as exc_info:
            OrderService.request_return("ORDER-101", "SKU-PHONE-CASE", "reason", "return_101_v1")
        
        assert "cannot be returned" in str(exc_info.value.message)


class TestOrderServiceRefund:
    """Test refund request business logic."""

    def test_request_refund_auto_approved(self):
        """Test auto-approval of refund under limit."""
        order = global_db.get_order("ORDER-103")
        refund_amount = 15.00  # Under $100 limit
        
        result = OrderService.request_refund("ORDER-103", refund_amount, "customer request", "refund_103_v1")
        assert result["success"] is True
        assert result["refund_status"] == RefundStatus.APPROVED.value

    def test_request_refund_exceeds_limit_escalates(self):
        """Test that refund over $100 limit escalates."""
        order = global_db.get_order("ORDER-105")  # $250 order
        
        result = OrderService.request_refund("ORDER-105", 150.0, "not satisfied", "refund_105_v1")
        assert result["success"] is True
        assert result["requires_escalation"] is True
        assert result["reason"] == EscalationReason.REFUND_LIMIT_EXCEEDED

    def test_request_refund_exceeds_order_amount_fails(self):
        """Test that refund exceeding order total fails."""
        with pytest.raises(BusinessValidationError) as exc_info:
            OrderService.request_refund("ORDER-103", 1000.0, "reason", "refund_huge")
        
        assert "exceeds the maximum refundable" in str(exc_info.value.message)

    def test_request_refund_zero_amount_fails(self):
        """Test that zero or negative refund fails."""
        with pytest.raises(BusinessValidationError):
            OrderService.request_refund("ORDER-103", 0.0, "reason", "refund_zero")


class TestEscalationEngine:
    """Test escalation rule engine."""

    def test_explicit_human_request_escalates(self):
        """Test explicit request for human agent triggers escalation."""
        ticket = Ticket(ticket_id="TICK-ESC-1", customer_id="CUST-001")
        message = "I need to speak with a human representative"
        
        result = EscalationEngine.evaluate_escalation(ticket, message)
        assert result is not None
        reason, explanation = result
        assert reason == EscalationReason.USER_REQUEST

    def test_escalate_keyword_in_message(self):
        """Test various escalation keywords trigger escalation."""
        ticket = Ticket(ticket_id="TICK-ESC-2", customer_id="CUST-001")
        
        for keyword in ["escalate", "supervisor", "manager", "agent"]:
            message = f"I need to {keyword} this issue"
            result = EscalationEngine.evaluate_escalation(ticket, message)
            assert result is not None, f"Failed to escalate on keyword: {keyword}"

    def test_complex_conversation_escalates(self):
        """Test that conversation with 5+ user messages escalates."""
        ticket = Ticket(ticket_id="TICK-COMPLEX", customer_id="CUST-001")
        
        # Add 5 user messages
        for i in range(5):
            ticket.messages.append(Message(role=MessageRole.USER, content=f"Message {i}"))
        
        result = EscalationEngine.evaluate_escalation(ticket, "Please help")
        assert result is not None
        reason, explanation = result
        assert reason == EscalationReason.COMPLEX_QUERY

    def test_return_window_escalation(self):
        """Test escalation when return requested outside window."""
        ticket = Ticket(ticket_id="TICK-WINDOW", customer_id="CUST-001")
        
        intent = LLMIntentExtraction(
            primary_intent=UserIntent.REQUEST_RETURN,
            confidence=0.9,
            order_id="ORDER-104",  # Delivered > 30 days ago
            explanation="Customer wants to return item",
        )
        
        result = EscalationEngine.evaluate_escalation(ticket, "Want to return", intent)
        assert result is not None
        reason, explanation = result
        assert reason == EscalationReason.EXPIRED_RETURN_WINDOW

    def test_refund_limit_escalation(self):
        """Test escalation when refund request exceeds limit."""
        ticket = Ticket(ticket_id="TICK-REFUND", customer_id="CUST-002")
        
        intent = LLMIntentExtraction(
            primary_intent=UserIntent.REQUEST_REFUND,
            confidence=0.9,
            order_id="ORDER-105",  # $250 order, exceeds limit
            explanation="Customer wants refund",
        )
        
        result = EscalationEngine.evaluate_escalation(ticket, "Need refund", intent)
        assert result is not None
        reason, explanation = result
        assert reason == EscalationReason.REFUND_LIMIT_EXCEEDED

    def test_no_escalation_needed(self):
        """Test that simple greeting doesn't escalate."""
        ticket = Ticket(ticket_id="TICK-GREET", customer_id="CUST-001")
        message = "Hello, how are you?"
        
        result = EscalationEngine.evaluate_escalation(ticket, message)
        assert result is None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
