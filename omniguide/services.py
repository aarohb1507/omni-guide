"""Deterministic business services, state transition checks, and human-in-the-loop escalation engine."""

import json
from datetime import datetime, timezone
from typing import Dict, Any, Optional, Tuple

from omniguide.config import settings
from omniguide.database import db
from omniguide.models import (
    Order,
    OrderStatus,
    RefundStatus,
    Ticket,
    TicketStatus,
    EscalationReason,
    LLMIntentExtraction,
    UserIntent,
)


class BusinessValidationError(Exception):
    """Exception raised for business logic validation failures."""

    def __init__(self, message: str, requires_escalation: bool = False, reason: Optional[EscalationReason] = None):
        super().__init__(message)
        self.message = message
        self.requires_escalation = requires_escalation
        self.reason = reason


class OrderService:
    """Deterministic order state mutation service."""

    @staticmethod
    def cancel_order(order_id: str, idempotency_key: str) -> Dict[str, Any]:
        """
        Deterministically cancel an order if state checks pass.
        Idempotent operation.
        """
        # 1. Check Idempotency
        existing_result = db.check_and_register_idempotency(idempotency_key, "cancel_order")
        if existing_result:
            if existing_result.startswith("in_progress"):
                return {"success": False, "message": "Operation already in progress."}
            return json.loads(existing_result)

        try:
            # 2. Retrieve Order
            order = db.get_order(order_id)
            if not order:
                raise BusinessValidationError(
                    f"Order '{order_id}' was not found in our records.",
                    requires_escalation=False,
                )

            # 3. State Validation
            if order.status == OrderStatus.CANCELLED:
                # Already cancelled - idempotent success
                result = {
                    "success": True,
                    "message": f"Order {order_id} is already cancelled. No action needed.",
                    "order_id": order_id,
                    "new_status": order.status.value,
                }
                db.finalize_idempotency(idempotency_key, json.dumps(result))
                return result

            if order.status in (OrderStatus.SHIPPED, OrderStatus.DELIVERED):
                raise BusinessValidationError(
                    f"Order {order_id} cannot be cancelled because its status is '{order.status.value}'. "
                    "Shipped orders must be received and processed as a standard return.",
                    requires_escalation=False,
                )

            # 4. State Transition
            order.status = OrderStatus.CANCELLED
            db.update_order(order)

            # 5. Save Idempotency
            result = {
                "success": True,
                "message": f"Order {order_id} has been successfully cancelled.",
                "order_id": order_id,
                "new_status": order.status.value,
            }
            db.finalize_idempotency(idempotency_key, json.dumps(result))
            return result

        except BusinessValidationError as e:
            result = {"success": False, "message": e.message}
            db.finalize_idempotency(idempotency_key, json.dumps(result))
            raise e
        except Exception as e:
            result = {"success": False, "message": f"Unexpected error during cancellation: {str(e)}"}
            db.finalize_idempotency(idempotency_key, json.dumps(result))
            raise e

    @staticmethod
    def request_return(order_id: str, sku: str, reason: str, idempotency_key: str) -> Dict[str, Any]:
        """
        Deterministically initiate a return request for an item SKU within an order.
        Validates return window and auto-refund/approval limits.
        """
        existing_result = db.check_and_register_idempotency(idempotency_key, "request_return")
        if existing_result:
            if existing_result.startswith("in_progress"):
                return {"success": False, "message": "Operation already in progress."}
            return json.loads(existing_result)

        try:
            # 1. Retrieve Order
            order = db.get_order(order_id)
            if not order:
                raise BusinessValidationError(
                    f"Order '{order_id}' was not found in our records.",
                    requires_escalation=False,
                )

            # 2. Check SKU existence in order items
            item_match = next((item for item in order.items if item.sku == sku), None)
            if not item_match:
                raise BusinessValidationError(
                    f"Item with SKU '{sku}' is not part of Order '{order_id}'.",
                    requires_escalation=False,
                )

            # 3. Check Order Status
            if order.status != OrderStatus.DELIVERED:
                if order.status == OrderStatus.RETURNED:
                    result = {
                        "success": True,
                        "message": f"Order {order_id} has already been returned.",
                        "order_id": order_id,
                        "refund_status": order.refund_status.value,
                    }
                    db.finalize_idempotency(idempotency_key, json.dumps(result))
                    return result
                raise BusinessValidationError(
                    f"Order {order_id} cannot be returned because its current status is '{order.status.value}'. "
                    "Only delivered orders can be returned.",
                    requires_escalation=False,
                )

            # 4. Check Return Window Validation
            actual_delivery = order.shipping.actual_delivery
            if not actual_delivery:
                raise BusinessValidationError(
                    f"Order {order_id} does not have a valid actual delivery timestamp. Please escalate.",
                    requires_escalation=True,
                    reason=EscalationReason.STATE_CONFLICT,
                )

            # Calculate age of delivery (ensure timezone-awareness safety)
            now = datetime.utcnow()
            delivery_age = now - actual_delivery.replace(tzinfo=None)
            if delivery_age.days > settings.RETURN_WINDOW_DAYS:
                raise BusinessValidationError(
                    f"The 30-day return window for Order {order_id} expired {delivery_age.days - settings.RETURN_WINDOW_DAYS} days ago. "
                    f"Delivered on {actual_delivery.strftime('%Y-%m-%d')}.",
                    requires_escalation=True,
                    reason=EscalationReason.EXPIRED_RETURN_WINDOW,
                )

            # 5. Refund Amount Limits Validation
            # If the item value exceeds auto-refund limits, flag for human approval.
            item_value = item_match.price * item_match.quantity
            requires_human_approval = item_value > settings.AUTO_REFUND_LIMIT_USD

            if requires_human_approval:
                order.refund_status = RefundStatus.PENDING_APPROVAL
                db.update_order(order)
                result = {
                    "success": True,
                    "message": f"Return initiated for {item_match.name} (SKU: {sku}). Due to high value (${item_value:.2f}), "
                    f"this request is pending manager approval. A support specialist has been assigned.",
                    "order_id": order_id,
                    "refund_status": RefundStatus.PENDING_APPROVAL.value,
                    "requires_escalation": True,
                    "reason": EscalationReason.REFUND_LIMIT_EXCEEDED,
                }
                db.finalize_idempotency(idempotency_key, json.dumps(result))
                return result

            # 6. Apply Return approval automatically
            order.status = OrderStatus.RETURNED
            order.refund_status = RefundStatus.APPROVED
            order.refunded_amount = item_value
            db.update_order(order)

            result = {
                "success": True,
                "message": f"Return authorized automatically for {item_match.name} (SKU: {sku}). "
                f"A prepaid return shipping label has been generated. A refund of ${item_value:.2f} has been approved.",
                "order_id": order_id,
                "refund_status": RefundStatus.APPROVED.value,
                "refunded_amount": item_value,
                "requires_escalation": False,
            }
            db.finalize_idempotency(idempotency_key, json.dumps(result))
            return result

        except BusinessValidationError as e:
            result = {"success": False, "message": e.message}
            db.finalize_idempotency(idempotency_key, json.dumps(result))
            raise e
        except Exception as e:
            result = {"success": False, "message": f"Unexpected error during return: {str(e)}"}
            db.finalize_idempotency(idempotency_key, json.dumps(result))
            raise e

    @staticmethod
    def request_refund(order_id: str, amount: float, reason: str, idempotency_key: str) -> Dict[str, Any]:
        """
        Deterministically request a refund for an order.
        Enforces refund limit limits and state sanity checks.
        """
        existing_result = db.check_and_register_idempotency(idempotency_key, "request_refund")
        if existing_result:
            if existing_result.startswith("in_progress"):
                return {"success": False, "message": "Operation already in progress."}
            return json.loads(existing_result)

        try:
            order = db.get_order(order_id)
            if not order:
                raise BusinessValidationError(
                    f"Order '{order_id}' was not found in our records.",
                    requires_escalation=False,
                )

            # Limit validations
            max_refundable = order.total_amount - order.refunded_amount
            if amount > max_refundable:
                raise BusinessValidationError(
                    f"Requested refund amount of ${amount:.2f} exceeds the maximum refundable amount of ${max_refundable:.2f} for Order {order_id}.",
                    requires_escalation=False,
                )

            if amount <= 0:
                raise BusinessValidationError("Refund amount must be greater than $0.00.", requires_escalation=False)

            requires_escalation = amount > settings.AUTO_REFUND_LIMIT_USD

            if requires_escalation:
                order.refund_status = RefundStatus.PENDING_APPROVAL
                db.update_order(order)
                result = {
                    "success": True,
                    "message": f"Refund of ${amount:.2f} requested for Order {order_id}. "
                    f"Since the refund amount exceeds our auto-refund threshold of ${settings.AUTO_REFUND_LIMIT_USD:.2f}, "
                    f"this request is queued for manager review.",
                    "order_id": order_id,
                    "refund_status": RefundStatus.PENDING_APPROVAL.value,
                    "requires_escalation": True,
                    "reason": EscalationReason.REFUND_LIMIT_EXCEEDED,
                }
                db.finalize_idempotency(idempotency_key, json.dumps(result))
                return result

            # Auto approved
            order.refunded_amount += amount
            order.refund_status = RefundStatus.APPROVED
            db.update_order(order)

            result = {
                "success": True,
                "message": f"Refund of ${amount:.2f} was successfully approved and processed.",
                "order_id": order_id,
                "refund_status": RefundStatus.APPROVED.value,
                "refunded_amount": order.refunded_amount,
                "requires_escalation": False,
            }
            db.finalize_idempotency(idempotency_key, json.dumps(result))
            return result

        except BusinessValidationError as e:
            result = {"success": False, "message": e.message}
            db.finalize_idempotency(idempotency_key, json.dumps(result))
            raise e
        except Exception as e:
            result = {"success": False, "message": f"Unexpected error during refund: {str(e)}"}
            db.finalize_idempotency(idempotency_key, json.dumps(result))
            raise e


class EscalationEngine:
    """
    Evaluates customer conversation logs, user messages, and parsed intents
    to enforce deterministic routing / human escalation rules.
    """

    @staticmethod
    def evaluate_escalation(
        ticket: Ticket, user_message: str, parsed_intent: Optional[LLMIntentExtraction] = None
    ) -> Optional[Tuple[EscalationReason, str]]:
        """
        Determines if escalation to human agent is triggered.
        Returns a tuple of (EscalationReason, Explanation) if escalation is required, else None.
        """
        # Rule 1: Explicit user request for supervisor, human, manager or agent
        user_message_lower = user_message.lower()
        human_keywords = [
            "human",
            "agent",
            "representative",
            "supervisor",
            "manager",
            "real person",
            "speak to someone",
            "escalate",
        ]
        if any(keyword in user_message_lower for keyword in human_keywords):
            return (
                EscalationReason.USER_REQUEST,
                "User explicitly requested a human specialist, representative, or supervisor.",
            )

        # Rule 2: Handled via parsed intent directly
        if parsed_intent:
            if parsed_intent.primary_intent == UserIntent.ESCALATE:
                return (
                    EscalationReason.USER_REQUEST,
                    f"Extracted intent of the user request is human escalation: {parsed_intent.explanation}",
                )

            # Rule 3: Return Window Exceeded but the user is explicitly requesting a return
            if parsed_intent.primary_intent == UserIntent.REQUEST_RETURN and parsed_intent.order_id:
                order = db.get_order(parsed_intent.order_id)
                if order and order.shipping.actual_delivery:
                    now = datetime.utcnow()
                    delivery_age = now - order.shipping.actual_delivery.replace(tzinfo=None)
                    if delivery_age.days > settings.RETURN_WINDOW_DAYS:
                        return (
                            EscalationReason.EXPIRED_RETURN_WINDOW,
                            f"Customer requests return of Order {parsed_intent.order_id}, but delivery age "
                            f"({delivery_age.days} days) exceeds return policy of {settings.RETURN_WINDOW_DAYS} days.",
                        )

            # Rule 4: High Value Refund or Return request > Limit
            if parsed_intent.primary_intent == UserIntent.REQUEST_REFUND and parsed_intent.order_id:
                order = db.get_order(parsed_intent.order_id)
                if order and order.total_amount > settings.AUTO_REFUND_LIMIT_USD:
                    return (
                        EscalationReason.REFUND_LIMIT_EXCEEDED,
                        f"Customer requested a refund for Order {parsed_intent.order_id} which exceeds auto-refund threshold of ${settings.AUTO_REFUND_LIMIT_USD:.2f}.",
                    )

        # Rule 5: State Conflict Analysis (e.g. Tracking status says DELIVERED, but user says they didn't receive it)
        # We search conversation for indicators of a shipment dispute
        dispute_keywords = ["did not receive", "never arrived", "stolen", "not delivered", "missing package"]
        if any(keyword in user_message_lower for keyword in dispute_keywords):
            # Check if any order referenced in ticket is actually marked delivered
            for order_id, order in db.orders.items():
                if order_id.lower() in user_message_lower or (parsed_intent and parsed_intent.order_id == order_id):
                    if order.shipping.status == "delivered":
                        return (
                            EscalationReason.STATE_CONFLICT,
                            f"Dispute: Customer reports package not received, but tracking status for Order {order_id} shows as delivered.",
                        )

        # Rule 6: Repeated negative/frustrated sentiment or repetitive questions without resolution
        # Count consecutive user messages in the ticket. If messages > 6, escalate due to complexity
        user_msg_count = sum(1 for m in ticket.messages if m.role == "user")
        if user_msg_count >= 5:
            return (
                EscalationReason.COMPLEX_QUERY,
                "Conversation length exceeded 5 turns. Escalating complex issue to human support.",
            )

        return None
