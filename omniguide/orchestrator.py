"""Agent Orchestrator representing the complete cognitive control loop of OmniGuide."""

import uuid
from datetime import datetime
from typing import List, Optional, Tuple, Dict, Any
import structlog

from omniguide.config import settings
from omniguide.database import db
from omniguide.models import (
    AgentResponse,
    Ticket,
    TicketStatus,
    Message,
    MessageRole,
    UserIntent,
    LLMIntentExtraction,
    EscalationReason,
)
from omniguide.services import OrderService, EscalationEngine, BusinessValidationError
from omniguide.policies import ALL_POLICIES
from omniguide.observability import tracker
from omniguide.llm import LLMClient

logger = structlog.get_logger()


class AgentOrchestrator:
    """Orchestrates intent extraction, state checks, business execution, and human escalation."""

    @staticmethod
    def _get_or_create_ticket(ticket_id: Optional[str], customer_id: str) -> Ticket:
        """Resolve an existing support ticket or instantiate a new session."""
        if ticket_id:
            ticket = db.get_ticket(ticket_id)
            if ticket:
                return ticket

        # Create new ticket if not found or not provided
        new_id = ticket_id or f"TICK-{uuid.uuid4().hex[:8].upper()}"
        ticket = Ticket(ticket_id=new_id, customer_id=customer_id, messages=[])
        db.save_ticket(ticket)
        return ticket

    @staticmethod
    def _build_context_string(customer_id: str, active_order_id: Optional[str] = None) -> str:
        """Constructs a consolidated snapshot of order records and policy documents."""
        context_parts = []

        # Find orders belonging to this customer
        customer_orders = [o for o in db.orders.values() if o.customer_id == customer_id]

        context_parts.append(f"Customer: {customer_id}")
        context_parts.append("--- CUSTOMER ORDERS ---")
        if customer_orders:
            for idx, o in enumerate(customer_orders):
                items_str = ", ".join([f"{it.name} (SKU: {it.sku}, Qty: {it.quantity}, Price: ${it.price})" for it in o.items])
                delivery_str = ""
                if o.shipping.actual_delivery:
                    delivery_str = f", Delivered: {o.shipping.actual_delivery.strftime('%Y-%m-%d %H:%M:%S')}"
                elif o.shipping.estimated_delivery:
                    delivery_str = f", Est Delivery: {o.shipping.estimated_delivery.strftime('%Y-%m-%d %H:%M:%S')}"

                context_parts.append(
                    f"{idx+1}. ID: {o.order_id} | Status: {o.status.value} | Total: ${o.total_amount:.2f} | "
                    f"Shipping Status: {o.shipping.status} | Tracking: {o.shipping.carrier} {o.shipping.tracking_number}{delivery_str} | "
                    f"Refund Status: {o.refund_status.value} | Refunded Amount: ${o.refunded_amount:.2f} | Items: [{items_str}]"
                )
        else:
            context_parts.append("No order records found for this customer.")

        # If a specific order is mentioned that does not belong to this customer, display it as cross-reference
        if active_order_id and active_order_id not in [o.order_id for o in customer_orders]:
            special_order = db.get_order(active_order_id)
            if special_order:
                items_str = ", ".join([f"{it.name} (SKU: {it.sku}, Qty: {it.quantity}, Price: ${it.price})" for it in special_order.items])
                context_parts.append("\n--- CROSS-REFERENCE ORDER (MENTIONED BY USER) ---")
                context_parts.append(
                    f"ID: {special_order.order_id} | Customer Owner: {special_order.customer_id} | "
                    f"Status: {special_order.status.value} | Total: ${special_order.total_amount:.2f} | "
                    f"Shipping Status: {special_order.shipping.status} | Items: [{items_str}]"
                )

        return "\n".join(context_parts)

    @classmethod
    async def process_message(cls, customer_id: str, message_content: str, ticket_id: Optional[str] = None) -> AgentResponse:
        """
        Executes a single step in the agent cognitive loop.
        Processes incoming messages, invokes deterministic backend checks, modifies DB state, and outputs answers.
        """
        logger.info("Processing message", customer_id=customer_id, ticket_id=ticket_id, content=message_content)

        # 1. Resolve Session State
        ticket = cls._get_or_create_ticket(ticket_id, customer_id)

        # 2. Short Circuit if already Escalated
        if ticket.status == TicketStatus.ESCALATED or ticket.escalated_to_human:
            escalated_msg = (
                "This ticket has been escalated to a human support representative. "
                "A specialist is reviewing your order history and will message you here shortly."
            )
            # Ensure consistency
            ticket.status = TicketStatus.ESCALATED
            ticket.escalated_to_human = True
            db.save_ticket(ticket)
            return AgentResponse(
                ticket_id=ticket.ticket_id,
                message=escalated_msg,
                escalated=True,
                escalation_reason=ticket.escalation_reason,
                actions_taken=[],
            )

        # 3. Save User Message to conversation history
        ticket.messages.append(Message(role=MessageRole.USER, content=message_content))

        # 4. Context Assembly
        # Scan last few messages for any mentioned order ID to make context retrieval smart
        mentioned_order_id = None
        import re
        matches = re.findall(r"ORDER-\d+", message_content.upper())
        if matches:
            mentioned_order_id = matches[0]
        else:
            # Look backwards in previous messages
            for msg in reversed(ticket.messages[:-1]):
                m = re.findall(r"ORDER-\d+", msg.content.upper())
                if m:
                    mentioned_order_id = m[0]
                    break

        db_context = cls._build_context_string(customer_id, mentioned_order_id)

        # 5. Intent Extraction (Validated Structured JSON Model)
        parsed_intent = LLMClient.extract_intent_and_entities(ticket.messages, db_context)
        logger.info("Extracted Intent", intent=parsed_intent.primary_intent, order_id=parsed_intent.order_id, sku=parsed_intent.sku)

        # Override active order ID if LLM parsed a different one
        if parsed_intent.order_id:
            mentioned_order_id = parsed_intent.order_id.upper()
            # Rebuild context if order_id changed
            db_context = cls._build_context_string(customer_id, mentioned_order_id)

        # 6. Evaluate Escalation Engine
        escalation_check = EscalationEngine.evaluate_escalation(ticket, message_content, parsed_intent)
        if escalation_check:
            reason, notes = escalation_check
            return cls._escalate_ticket(ticket, reason, notes)

        # 7. Action Execution Loop
        actions_taken = []
        agent_message = ""

        try:
            if parsed_intent.primary_intent == UserIntent.CANCEL_ORDER:
                if not mentioned_order_id:
                    agent_message = "I see you would like to cancel your order. Could you please provide your Order ID (e.g. ORDER-101) so I can assist you?"
                else:
                    idempotency_key = f"cancel_{ticket.ticket_id}_{mentioned_order_id}"
                    actions_taken.append(f"Invoking cancel_order for {mentioned_order_id}")
                    service_result = OrderService.cancel_order(mentioned_order_id, idempotency_key)
                    agent_message = service_result["message"]

            elif parsed_intent.primary_intent == UserIntent.REQUEST_RETURN:
                if not mentioned_order_id:
                    agent_message = (
                        "I can certainly help you with a return. Could you please provide your Order ID (e.g. ORDER-101) "
                        "and the SKU or item name of the product you'd like to return?"
                    )
                elif not parsed_intent.sku:
                    # Let's see if we can find a single item in the order to make UX friendly
                    order = db.get_order(mentioned_order_id)
                    if order and len(order.items) == 1:
                        target_sku = order.items[0].sku
                        idempotency_key = f"return_{ticket.ticket_id}_{mentioned_order_id}_{target_sku}"
                        actions_taken.append(f"Invoking request_return for {mentioned_order_id} SKU {target_sku}")
                        service_result = OrderService.request_return(
                            mentioned_order_id, target_sku, parsed_intent.reason or "No reason provided", idempotency_key
                        )
                        agent_message = service_result["message"]
                        if service_result.get("requires_escalation"):
                            return cls._escalate_ticket(ticket, service_result["reason"], service_result["message"])
                    else:
                        agent_message = (
                            f"I found Order {mentioned_order_id}. To proceed with the return, "
                            f"could you please specify which item's SKU or name you would like to return?"
                        )
                else:
                    target_sku = parsed_intent.sku.upper()
                    idempotency_key = f"return_{ticket.ticket_id}_{mentioned_order_id}_{target_sku}"
                    actions_taken.append(f"Invoking request_return for {mentioned_order_id} SKU {target_sku}")
                    service_result = OrderService.request_return(
                        mentioned_order_id, target_sku, parsed_intent.reason or "No reason provided", idempotency_key
                    )
                    agent_message = service_result["message"]
                    if service_result.get("requires_escalation"):
                        return cls._escalate_ticket(ticket, service_result["reason"], service_result["message"])

            elif parsed_intent.primary_intent == UserIntent.REQUEST_REFUND:
                if not mentioned_order_id:
                    agent_message = "I see you're asking for a refund. Could you please provide the Order ID to get started?"
                else:
                    order = db.get_order(mentioned_order_id)
                    if not order:
                        agent_message = f"I'm sorry, I couldn't find an order with ID '{mentioned_order_id}' in our records."
                    else:
                        idempotency_key = f"refund_{ticket.ticket_id}_{mentioned_order_id}"
                        # Default to full refund amount if not parsed, up to remaining refundable
                        refund_amount = order.total_amount - order.refunded_amount
                        actions_taken.append(f"Invoking request_refund for {mentioned_order_id} with amount ${refund_amount:.2f}")
                        service_result = OrderService.request_refund(
                            mentioned_order_id, refund_amount, parsed_intent.reason or "No reason provided", idempotency_key
                        )
                        agent_message = service_result["message"]
                        if service_result.get("requires_escalation"):
                            return cls._escalate_ticket(ticket, service_result["reason"], service_result["message"])

            elif parsed_intent.primary_intent == UserIntent.CHECK_ORDER_STATUS:
                if not mentioned_order_id:
                    agent_message = "Certainly! Could you please provide your Order ID (e.g. ORDER-101) so I can retrieve your status and tracking info?"
                else:
                    order = db.get_order(mentioned_order_id)
                    if not order:
                        agent_message = f"I couldn't find any order matching ID '{mentioned_order_id}'."
                    else:
                        actions_taken.append(f"Checked tracking for {mentioned_order_id}")
                        est_del = f", Estimated Delivery: {order.shipping.estimated_delivery.strftime('%Y-%m-%d')}" if order.shipping.estimated_delivery else ""
                        act_del = f", Delivered On: {order.shipping.actual_delivery.strftime('%Y-%m-%d')}" if order.shipping.actual_delivery else ""
                        agent_message = (
                            f"**Order {mentioned_order_id} Status Summary**:\n"
                            f"- Order Status: **{order.status.value.upper()}**\n"
                            f"- Shipping Carrier: {order.shipping.carrier}\n"
                            f"- Tracking Number: `{order.shipping.tracking_number}`\n"
                            f"- Shipping Status: **{order.shipping.status.upper()}**\n"
                            f"- Delivery Info: {act_del or est_del or 'Pending Shipment'}\n"
                            f"- Delivery Address: {order.shipping.address}"
                        )

            else:
                # GREETING, INQUIRE_POLICY, OTHER
                # Hand over to conversational engine grounded strictly in verified facts and policies
                actions_taken.append("Generating conversational policy response")
                agent_message = LLMClient.generate_policy_response(
                    ticket.messages,
                    policy_context=ALL_POLICIES,
                    order_context=db_context,
                )

        except BusinessValidationError as e:
            # Handle standard business violations (e.g. return window expired, invalid state)
            actions_taken.append(f"Business violation: {e.message}")
            if e.requires_escalation:
                return cls._escalate_ticket(ticket, e.reason or EscalationReason.STATE_CONFLICT, e.message)
            agent_message = f"I'm sorry, but we cannot complete this action: {e.message}"

        except Exception as e:
            # Unexpected system error: Escalate safely
            logger.error("System error in orchestrator action loop", error=str(e))
            return cls._escalate_ticket(
                ticket,
                EscalationReason.STATE_CONFLICT,
                f"An unexpected technical issue occurred during processing: {str(e)}",
            )

        # 8. Post-process and save conversation step
        ticket.messages.append(Message(role=MessageRole.ASSISTANT, content=agent_message))
        db.save_ticket(ticket)

        return AgentResponse(
            ticket_id=ticket.ticket_id,
            message=agent_message,
            escalated=False,
            actions_taken=actions_taken,
        )

    @classmethod
    def _escalate_ticket(cls, ticket: Ticket, reason: EscalationReason, notes: str) -> AgentResponse:
        """Helper to mark ticket state as escalated and notify the caller."""
        logger.info("Escalating ticket to human specialist", ticket_id=ticket.ticket_id, reason=reason, notes=notes)

        ticket.status = TicketStatus.ESCALATED
        ticket.escalated_to_human = True
        ticket.escalation_reason = reason
        ticket.escalation_notes = notes

        escalation_message = (
            f"⚠️ **Support Specialist Requested**\n"
            f"This request has been escalated to a human specialist.\n"
            f"**Reason**: {reason.value.replace('_', ' ').title()}\n"
            f"**Details**: {notes}\n\n"
            f"A customer service specialist is reviewing your file and will respond directly here. "
            f"Rest assured, your issue is being prioritized."
        )

        ticket.messages.append(Message(role=MessageRole.ASSISTANT, content=escalation_message))
        db.save_ticket(ticket)

        return AgentResponse(
            ticket_id=ticket.ticket_id,
            message=escalation_message,
            escalated=True,
            escalation_reason=reason,
            actions_taken=[f"Escalated ticket due to {reason.value}"],
        )
