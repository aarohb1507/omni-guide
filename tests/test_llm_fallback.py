"""Unit tests for OmniGuide LLM fallback behavior."""

import pytest
from omniguide.llm import LLMClient
from omniguide.models import Message, MessageRole, UserIntent


class TestLLMFallbackIntentExtraction:
    """Test deterministic fallback intent extraction when LLM is unavailable."""

    def test_fallback_greeting_intent(self):
        """Test greeting intent detection in fallback mode."""
        message = "Hello! How are you doing today?"
        intent = LLMClient._fallback_extract_intent(message)
        
        assert intent.primary_intent == UserIntent.GREETING
        assert intent.confidence >= 0.9

    def test_fallback_cancel_order_intent(self):
        """Test cancel order intent detection."""
        messages = [
            "I want to cancel my order ORDER-101",
            "Can you cancel order ORDER-102?",
            "Stop order ORDER-103",
            "Void my ORDER-104",
        ]
        
        for msg in messages:
            intent = LLMClient._fallback_extract_intent(msg)
            assert intent.primary_intent == UserIntent.CANCEL_ORDER, f"Failed on: {msg}"

    def test_fallback_return_intent(self):
        """Test return request intent detection."""
        messages = [
            "I want to return ORDER-101",
            "Can I send back my item?",
            "Post back the defective product ORDER-102",
        ]
        
        for msg in messages:
            intent = LLMClient._fallback_extract_intent(msg)
            assert intent.primary_intent == UserIntent.REQUEST_RETURN, f"Failed on: {msg}"

    def test_fallback_refund_intent(self):
        """Test refund request intent detection."""
        messages = [
            "Can I get a refund for ORDER-101?",
            "Money back for ORDER-102",
            "Reimburse ORDER-103",
        ]
        
        for msg in messages:
            intent = LLMClient._fallback_extract_intent(msg)
            assert intent.primary_intent == UserIntent.REQUEST_REFUND, f"Failed on: {msg}"

    def test_fallback_status_check_intent(self):
        """Test order status check intent detection."""
        messages = [
            "Where is my order ORDER-101?",
            "Track ORDER-102",
            "Delivered status ORDER-103?",
        ]
        
        for msg in messages:
            intent = LLMClient._fallback_extract_intent(msg)
            assert intent.primary_intent == UserIntent.CHECK_ORDER_STATUS, f"Failed on: {msg}"

    def test_fallback_policy_inquiry_intent(self):
        """Test policy inquiry intent detection."""
        messages = [
            "What's your return policy?",
            "How long can I return?",
            "What are the rules?",
        ]
        
        for msg in messages:
            intent = LLMClient._fallback_extract_intent(msg)
            assert intent.primary_intent == UserIntent.INQUIRE_POLICY, f"Failed on: {msg}"

    def test_fallback_escalate_intent(self):
        """Test escalation request intent detection."""
        messages = [
            "I want to escalate this",
            "Agent please",
            "Supervisor needed",
            "Human representative please",
        ]
        
        for msg in messages:
            intent = LLMClient._fallback_extract_intent(msg)
            assert intent.primary_intent == UserIntent.ESCALATE, f"Failed on: {msg}"

    def test_fallback_order_id_extraction(self):
        """Test order ID regex extraction."""
        message = "What's the status of ORDER-123?"
        intent = LLMClient._fallback_extract_intent(message)
        
        assert intent.order_id == "ORDER-123"

    def test_fallback_sku_extraction(self):
        """Test SKU extraction."""
        message = "I want to return the SKU-LAPTOP from my order"
        intent = LLMClient._fallback_extract_intent(message)
        
        assert intent.sku == "SKU-LAPTOP"

    def test_fallback_multiple_order_ids(self):
        """Test that first order ID is captured when multiple are mentioned."""
        message = "Return ORDER-101 and ORDER-102"
        intent = LLMClient._fallback_extract_intent(message)
        
        # Should capture first match
        assert intent.order_id == "ORDER-101"

    def test_fallback_confidence_score(self):
        """Test that confidence is always between 0.0 and 1.0."""
        messages = [
            "Hello",
            "Cancel order ORDER-101",
            "What is your policy?",
            "Random text xyz",
        ]
        
        for msg in messages:
            intent = LLMClient._fallback_extract_intent(msg)
            assert 0.0 <= intent.confidence <= 1.0


class TestLLMFallbackResponse:
    """Test deterministic fallback response generation."""

    def test_fallback_greeting_response(self):
        """Test greeting response in fallback mode."""
        conversation = [
            Message(role=MessageRole.USER, content="Hi there!")
        ]
        
        response = LLMClient._fallback_generate_response(conversation, "", None)
        assert response is not None
        assert len(response) > 0
        assert "help" in response.lower() or "assistant" in response.lower()

    def test_fallback_cancel_response(self):
        """Test cancel order response."""
        conversation = [
            Message(role=MessageRole.USER, content="I want to cancel my order")
        ]
        
        response = LLMClient._fallback_generate_response(conversation, "", None)
        assert "cancel" in response.lower() or "order id" in response.lower()

    def test_fallback_return_response(self):
        """Test return request response."""
        conversation = [
            Message(role=MessageRole.USER, content="Can I return this?")
        ]
        
        response = LLMClient._fallback_generate_response(conversation, "", None)
        assert "return" in response.lower()

    def test_fallback_policy_response(self):
        """Test policy inquiry response."""
        conversation = [
            Message(role=MessageRole.USER, content="What's your return policy?")
        ]
        
        response = LLMClient._fallback_generate_response(conversation, "", None)
        assert "30" in response or "policy" in response.lower()

    def test_fallback_with_order_context(self):
        """Test that fallback uses order context when provided."""
        conversation = [
            Message(role=MessageRole.USER, content="What's the status of my order?")
        ]
        order_context = "Order STATUS: DELIVERED, Tracking: ABC123"
        
        response = LLMClient._fallback_generate_response(conversation, "", order_context)
        assert response is not None
        assert len(response) > 0

    def test_fallback_default_response(self):
        """Test that fallback provides a helpful default for unknown queries."""
        conversation = [
            Message(role=MessageRole.USER, content="Zxcvbnm asdfghjkl qwerty")
        ]
        
        response = LLMClient._fallback_generate_response(conversation, "", None)
        assert response is not None
        # Should provide some guidance
        assert "specialist" in response.lower() or "help" in response.lower()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
