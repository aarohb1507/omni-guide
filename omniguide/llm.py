"""LLM integration layer with robust structured output parsing, error correction, and fallback capabilities."""

import os
import json
import time
from typing import List, Optional
import structlog
from openai import OpenAI
from pydantic import ValidationError

from omniguide.config import settings
from omniguide.models import Message, LLMIntentExtraction, UserIntent
from omniguide.observability import tracker

logger = structlog.get_logger()

# Initialize OpenAI client safely
client = None
if settings.OPENAI_API_KEY:
    client = OpenAI(api_key=settings.OPENAI_API_KEY)
else:
    # Try to read from environment variable directly
    api_key = os.getenv("OPENAI_API_KEY")
    if api_key:
        client = OpenAI(api_key=api_key)


class LLMClient:
    """Manages LLM interaction, structured validation, and fallback operations."""

    @staticmethod
    def extract_intent_and_entities(
        conversation: List[Message], context_str: str, retries: int = settings.MAX_PARSE_RETRIES
    ) -> LLMIntentExtraction:
        """
        Extracts structured user intent, order ID, SKU, and reasons using OpenAI's response_format.
        Implements robust fallbacks when OpenAI is not available.
        """
        user_messages = [msg for msg in conversation if msg.role == "user"]
        last_user_message = user_messages[-1].content if user_messages else ""

        # Prepare system prompt for extraction
        system_prompt = (
            "You are an expert intent extraction and entity recognition model for an e-commerce platform.\n"
            "Analyze the last user message in the context of the entire conversation and provided database records.\n"
            "Your job is to identify the primary intent, order ID (e.g. ORDER-101), item SKU (e.g. SKU-EARBUDS), "
            "and reason or explanation.\n\n"
            f"--- DATABASE & SYSTEM CONTEXT ---\n{context_str}\n\n"
            "Identify the most specific intent from: greeting, check_order_status, cancel_order, request_return, "
            "request_refund, inquire_policy, escalate, other.\n"
            "Set confidence strictly between 0.0 and 1.0."
        )

        formatted_messages = [
            {"role": "system", "content": system_prompt},
        ]
        # Append latest messages (keep context lightweight, say up to last 6 messages)
        for msg in conversation[-6:]:
            formatted_messages.append({"role": msg.role.value, "content": msg.content})

        if client:
            for attempt in range(retries + 1):
                start_time = time.time()
                try:
                    logger.info("Calling OpenAI Structured Output API", attempt=attempt, model=settings.LLM_MODEL)
                    response = client.beta.chat.completions.parse(
                        model=settings.LLM_MODEL,
                        messages=formatted_messages,
                        response_format=LLMIntentExtraction,
                        temperature=settings.LLM_TEMPERATURE,
                    )
                    latency = time.time() - start_time
                    parsed_result = response.choices[0].message.parsed
                    if parsed_result:
                        usage = response.usage
                        prompt_tokens = usage.prompt_tokens if usage else 0
                        completion_tokens = usage.completion_tokens if usage else 0
                        tracker.record_llm_call(
                            settings.LLM_MODEL, prompt_tokens, completion_tokens, latency, "success"
                        )
                        logger.info("Successfully extracted intent via LLM", intent=parsed_result.primary_intent)
                        return parsed_result
                except Exception as e:
                    latency = time.time() - start_time
                    tracker.record_llm_call(settings.LLM_MODEL, 0, 0, latency, "error")
                    logger.warn("OpenAI API call or parsing failed", error=str(e), attempt=attempt)
                    if attempt == retries:
                        break

        # Fallback Rule-Based Parser (for offline evaluation, local testing, or API failure)
        logger.info("Utilizing deterministic fallback intent extraction")
        return LLMClient._fallback_extract_intent(last_user_message)

    @staticmethod
    def generate_policy_response(
        conversation: List[Message], policy_context: str, order_context: Optional[str] = None
    ) -> str:
        """
        Generates conversational support response based strictly on verified policy and order context.
        """
        system_prompt = (
            "You are OmniGuide, a helpful, precise, and polite e-commerce AI assistant.\n"
            "Adhere strictly to the provided company policies and order status database records.\n"
            "CRITICAL: Never lie, make up order details, or promise outcomes that contradict policies.\n"
            "If an operation requires escalation or manager review, explain why politely and state "
            "that a human specialist has been notified to assist.\n\n"
            f"--- STORE POLICIES ---\n{policy_context}\n\n"
        )
        if order_context:
            system_prompt += f"--- RELEVANT ORDER DATA ---\n{order_context}\n\n"

        system_prompt += (
            "Be conversational, professional, concise, and helpful. "
            "If the customer is frustrated, maintain a calm and supportive tone."
        )

        formatted_messages = [
            {"role": "system", "content": system_prompt},
        ]
        for msg in conversation[-10:]:
            formatted_messages.append({"role": msg.role.value, "content": msg.content})

        if client:
            start_time = time.time()
            try:
                response = client.chat.completions.create(
                    model=settings.LLM_MODEL,
                    messages=formatted_messages,
                    temperature=settings.LLM_TEMPERATURE,
                )
                latency = time.time() - start_time
                usage = response.usage
                prompt_tokens = usage.prompt_tokens if usage else 0
                completion_tokens = usage.completion_tokens if usage else 0
                tracker.record_llm_call(
                    settings.LLM_MODEL, prompt_tokens, completion_tokens, latency, "success"
                )
                return response.choices[0].message.content or "I apologize, I am having trouble forming a response."
            except Exception as e:
                latency = time.time() - start_time
                tracker.record_llm_call(settings.LLM_MODEL, 0, 0, latency, "error")
                logger.error("OpenAI text completion failed", error=str(e))

        # Fallback message generator when offline
        return LLMClient._fallback_generate_response(conversation, policy_context, order_context)

    @staticmethod
    def _fallback_extract_intent(message: str) -> LLMIntentExtraction:
        """Rule-based intent extractor for deterministic fallback behavior."""
        msg = message.lower()
        order_id = None
        sku = None

        # Simple order extraction
        import re

        order_match = re.search(r"order-\d+", msg)
        if order_match:
            order_id = order_match.group(0).upper()

        sku_match = re.search(r"sku-[a-z0-9\-]+", msg)
        if sku_match:
            sku = sku_match.group(0).upper()

        # Rule match intent
        if any(w in msg for w in ["hi", "hello", "hey", "greetings"]):
            intent = UserIntent.GREETING
        elif any(w in msg for w in ["cancel", "stop order", "void order"]):
            intent = UserIntent.CANCEL_ORDER
        elif any(w in msg for w in ["return", "send back", "post back"]):
            intent = UserIntent.REQUEST_RETURN
        elif any(w in msg for w in ["refund", "money back", "reimburse"]):
            intent = UserIntent.REQUEST_REFUND
        elif any(w in msg for w in ["status", "where is my", "tracking", "track", "delivered"]):
            intent = UserIntent.CHECK_ORDER_STATUS
        elif any(w in msg for w in ["policy", "rules", "how long", "can i"]):
            intent = UserIntent.INQUIRE_POLICY
        elif any(w in msg for w in ["human", "escalate", "agent", "supervisor", "representative"]):
            intent = UserIntent.ESCALATE
        else:
            intent = UserIntent.OTHER

        return LLMIntentExtraction(
            primary_intent=intent,
            confidence=0.9,
            order_id=order_id,
            sku=sku,
            reason="Extracted via rule-based fallback system.",
            explanation="Deterministic rule-based regex fallback matched pattern.",
        )

    @staticmethod
    def _fallback_generate_response(
        conversation: List[Message], policy_context: str, order_context: Optional[str]
    ) -> str:
        """Rule-based conversational fallback when offline/no API key."""
        user_msg = conversation[-1].content.lower()

        if any(w in user_msg for w in ["hi", "hello", "hey"]):
            return "Hello! I am OmniGuide, your virtual shopping helper. How can I assist you with your order today?"

        if "cancel" in user_msg:
            return (
                "I can assist with cancelling your order. "
                "Please verify your order number (e.g. ORDER-101) so I can verify its eligibility."
            )

        if "return" in user_msg:
            return (
                "I'd be happy to guide you through our return process. "
                "Our policy allows returns within 30 days of delivery. Please provide your order ID and the item SKU."
            )

        if "refund" in user_msg:
            return (
                "For refund requests, we process them automatically for eligible cancelled or returned items. "
                "Could you please share your order details?"
            )

        if "status" in user_msg or "where" in user_msg or "track" in user_msg:
            if order_context:
                return f"Based on our records: {order_context}. Let me know if you need help with anything else!"
            return "Please provide your Order ID (e.g., ORDER-101) so I can check its current status."

        if "policy" in user_msg or "how long" in user_msg:
            return (
                "We accept returns within 30 days of delivery for standard orders. "
                "Refunds are processed automatically for authorized returns within 3-5 business days. "
                "Cancellations are allowed before shipment."
            )

        return (
            "I understand your request, but I want to make sure I get it right. "
            "Let me check if a human support specialist should step in to assist you further."
        )
