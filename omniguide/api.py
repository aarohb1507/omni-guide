"""FastAPI REST API for OmniGuide support agent."""

import logging
from contextlib import asynccontextmanager
from typing import Optional
from fastapi import FastAPI, HTTPException, Body
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from prometheus_client import generate_latest
import structlog

from omniguide.config import settings
from omniguide.database import db
from omniguide.orchestrator import AgentOrchestrator
from omniguide.observability import tracker
from omniguide.models import AgentResponse, Message, MessageRole

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan context manager for startup/shutdown."""
    logger.info("OmniGuide API Starting", environment=settings.ENVIRONMENT, log_level=settings.LOG_LEVEL)
    yield
    logger.info("OmniGuide API Shutting Down")


app = FastAPI(
    title="OmniGuide Support Agent API",
    description="Deterministic AI support agent for e-commerce",
    version="0.1.0",
    lifespan=lifespan,
)


# Health & Status Endpoints
@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": "omniguide",
        "environment": settings.ENVIRONMENT,
    }


@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint."""
    return generate_latest()


@app.get("/telemetry/summary")
async def telemetry_summary():
    """Retrieve aggregated telemetry and cost tracking summary."""
    summary = tracker.get_summary()
    return {
        "status": "success",
        "data": summary,
    }


# Conversation Management Endpoints
class MessageRequest(BaseModel):
    """Request body for sending a message to a ticket."""

    customer_id: str
    message: str
    ticket_id: Optional[str] = None


@app.post("/tickets/message")
async def send_message(request: MessageRequest):
    """
    Send a user message to the support agent.
    Creates a new ticket if ticket_id is not provided.
    Returns agent response and ticket state.
    """
    try:
        logger.info("Processing user message", customer_id=request.customer_id, ticket_id=request.ticket_id)

        # Execute agent orchestrator
        response: AgentResponse = await AgentOrchestrator.process_message(
            customer_id=request.customer_id,
            message_content=request.message,
            ticket_id=request.ticket_id,
        )

        return {
            "status": "success",
            "ticket_id": response.ticket_id,
            "message": response.message,
            "escalated": response.escalated,
            "escalation_reason": response.escalation_reason.value if response.escalation_reason else None,
            "actions_taken": response.actions_taken,
        }

    except Exception as e:
        logger.error("Error processing message", error=str(e))
        raise HTTPException(status_code=500, detail=f"Failed to process message: {str(e)}")


@app.get("/tickets/{ticket_id}")
async def get_ticket(ticket_id: str):
    """Retrieve ticket history and current state."""
    try:
        ticket = db.get_ticket(ticket_id)
        if not ticket:
            raise HTTPException(status_code=404, detail=f"Ticket {ticket_id} not found")

        messages_data = []
        for msg in ticket.messages:
            messages_data.append(
                {
                    "role": msg.role.value,
                    "content": msg.content,
                    "timestamp": msg.timestamp.isoformat(),
                }
            )

        return {
            "status": "success",
            "ticket_id": ticket.ticket_id,
            "customer_id": ticket.customer_id,
            "ticket_status": ticket.status.value,
            "escalated": ticket.escalated_to_human,
            "escalation_reason": ticket.escalation_reason.value if ticket.escalation_reason else None,
            "escalation_notes": ticket.escalation_notes,
            "messages": messages_data,
            "created_at": ticket.created_at.isoformat(),
            "updated_at": ticket.updated_at.isoformat(),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error retrieving ticket", ticket_id=ticket_id, error=str(e))
        raise HTTPException(status_code=500, detail=f"Failed to retrieve ticket: {str(e)}")


@app.get("/tickets")
async def list_tickets(customer_id: Optional[str] = None):
    """List all tickets, optionally filtered by customer."""
    try:
        all_tickets = db.list_tickets()

        if customer_id:
            all_tickets = [t for t in all_tickets if t.customer_id == customer_id]

        tickets_data = []
        for ticket in all_tickets:
            tickets_data.append(
                {
                    "ticket_id": ticket.ticket_id,
                    "customer_id": ticket.customer_id,
                    "status": ticket.status.value,
                    "escalated": ticket.escalated_to_human,
                    "message_count": len(ticket.messages),
                    "created_at": ticket.created_at.isoformat(),
                    "updated_at": ticket.updated_at.isoformat(),
                }
            )

        return {
            "status": "success",
            "total": len(tickets_data),
            "tickets": tickets_data,
        }
    except Exception as e:
        logger.error("Error listing tickets", error=str(e))
        raise HTTPException(status_code=500, detail=f"Failed to list tickets: {str(e)}")


# Order Information Endpoints
@app.get("/orders/{order_id}")
async def get_order(order_id: str):
    """Retrieve order details."""
    try:
        order = db.get_order(order_id)
        if not order:
            raise HTTPException(status_code=404, detail=f"Order {order_id} not found")

        items_data = [
            {
                "sku": item.sku,
                "name": item.name,
                "quantity": item.quantity,
                "price": item.price,
            }
            for item in order.items
        ]

        shipping_data = {
            "carrier": order.shipping.carrier,
            "tracking_number": order.shipping.tracking_number,
            "status": order.shipping.status,
            "address": order.shipping.address,
            "estimated_delivery": order.shipping.estimated_delivery.isoformat() if order.shipping.estimated_delivery else None,
            "actual_delivery": order.shipping.actual_delivery.isoformat() if order.shipping.actual_delivery else None,
        }

        return {
            "status": "success",
            "order_id": order.order_id,
            "customer_id": order.customer_id,
            "order_status": order.status.value,
            "total_amount": order.total_amount,
            "refund_status": order.refund_status.value,
            "refunded_amount": order.refunded_amount,
            "items": items_data,
            "shipping": shipping_data,
            "created_at": order.created_at.isoformat(),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error retrieving order", order_id=order_id, error=str(e))
        raise HTTPException(status_code=500, detail=f"Failed to retrieve order: {str(e)}")


@app.get("/customer/{customer_id}/orders")
async def list_customer_orders(customer_id: str):
    """List all orders for a specific customer."""
    try:
        customer_orders = [o for o in db.orders.values() if o.customer_id == customer_id]

        orders_data = [
            {
                "order_id": o.order_id,
                "status": o.status.value,
                "total_amount": o.total_amount,
                "refund_status": o.refund_status.value,
                "created_at": o.created_at.isoformat(),
            }
            for o in customer_orders
        ]

        return {
            "status": "success",
            "customer_id": customer_id,
            "total_orders": len(orders_data),
            "orders": orders_data,
        }
    except Exception as e:
        logger.error("Error listing customer orders", customer_id=customer_id, error=str(e))
        raise HTTPException(status_code=500, detail=f"Failed to list orders: {str(e)}")


# System Management Endpoints
@app.post("/reset")
async def reset_database():
    """Reset database to seed state (for testing/demo purposes)."""
    if settings.ENVIRONMENT not in ("development", "testing"):
        raise HTTPException(status_code=403, detail="Reset not allowed in production")

    try:
        db.reset_db()
        logger.info("Database reset to seed state")
        return {
            "status": "success",
            "message": "Database reset to seed state",
        }
    except Exception as e:
        logger.error("Error resetting database", error=str(e))
        raise HTTPException(status_code=500, detail=f"Failed to reset database: {str(e)}")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "omniguide.api:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.ENVIRONMENT == "development",
        log_level=settings.LOG_LEVEL.lower(),
    )
