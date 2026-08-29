"""Observability, telemetry, latency/cost measurement, and prometheus metrics tracking."""

import time
import threading
from typing import Dict, Any, List, Optional
import structlog
from prometheus_client import Counter, Histogram, Gauge

logger = structlog.get_logger()

# 1. Prometheus Metrics Definitions
LLM_CALLS_TOTAL = Counter(
    "omniguide_llm_calls_total",
    "Total number of LLM API requests",
    ["model", "status"]
)
LLM_LATENCY_SECONDS = Histogram(
    "omniguide_llm_latency_seconds",
    "Latency of LLM API calls in seconds",
    ["model"],
    buckets=(0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, float("inf"))
)
LLM_TOKENS_TOTAL = Counter(
    "omniguide_llm_tokens_total",
    "Total input and output tokens consumed",
    ["model", "type"]  # type: "prompt" or "completion"
)
LLM_COST_USD = Counter(
    "omniguide_llm_cost_usd",
    "Estimated cumulative cost of LLM requests in USD",
    ["model"]
)
SYSTEM_ACTIONS_TOTAL = Counter(
    "omniguide_system_actions_total",
    "Total number of deterministic system operations executed",
    ["action_type", "success"]
)
ESCALATIONS_TOTAL = Counter(
    "omniguide_escalations_total",
    "Total number of tickets escalated to human support",
    ["reason"]
)


# Pricing per 1,000,000 tokens (as of late 2024 / 2025/ 2026 pricing guidelines)
MODEL_PRICING = {
    "gpt-4o-mini": {"prompt": 0.150, "completion": 0.600},
    "gpt-4o": {"prompt": 2.50, "completion": 10.00},  # reduced/standard pricing
}


class ObservabilityTracker:
    """Centralized telemetry and tracking store for cost, latency, and success auditing."""

    def __init__(self):
        self._lock = threading.Lock()
        self.total_calls = 0
        self.total_cost_usd = 0.0
        self.total_prompt_tokens = 0
        self.total_completion_tokens = 0
        self.actions_logged: List[Dict[str, Any]] = []
        self.call_history: List[Dict[str, Any]] = []

    def record_llm_call(
        self, model: str, prompt_tokens: int, completion_tokens: int, latency_seconds: float, status: str = "success"
    ):
        """Records token usage, model pricing calculations, and latency performance."""
        with self._lock:
            self.total_calls += 1
            self.total_prompt_tokens += prompt_tokens
            self.total_completion_tokens += completion_tokens

            # Calculate cost
            pricing = MODEL_PRICING.get(model, MODEL_PRICING["gpt-4o-mini"])
            call_cost = (
                (prompt_tokens / 1_000_000.0) * pricing["prompt"]
                + (completion_tokens / 1_000_000.0) * pricing["completion"]
            )
            self.total_cost_usd += call_cost

            # Log history snapshot
            call_info = {
                "timestamp": time.time(),
                "model": model,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "latency_seconds": latency_seconds,
                "cost_usd": call_cost,
                "status": status,
            }
            self.call_history.append(call_info)

            # Update Prometheus
            LLM_CALLS_TOTAL.labels(model=model, status=status).inc()
            LLM_LATENCY_SECONDS.labels(model=model).observe(latency_seconds)
            LLM_TOKENS_TOTAL.labels(model=model, type="prompt").inc(prompt_tokens)
            LLM_TOKENS_TOTAL.labels(model=model, type="completion").inc(completion_tokens)
            LLM_COST_USD.labels(model=model).inc(call_cost)

            logger.info(
                "LLM performance metrics recorded",
                model=model,
                cost=f"${call_cost:.6f}",
                latency=f"{latency_seconds:.2f}s",
                total_accumulated_cost=f"${self.total_cost_usd:.6f}",
            )

    def record_action(self, action_type: str, success: bool, extra_details: Optional[Dict[str, Any]] = None):
        """Tracks deterministic business state transformations."""
        with self._lock:
            self.actions_logged.append(
                {
                    "timestamp": time.time(),
                    "action_type": action_type,
                    "success": success,
                    "details": extra_details or {},
                }
            )
            SYSTEM_ACTIONS_TOTAL.labels(action_type=action_type, success=str(success)).inc()
            logger.info("Business action tracked", action_type=action_type, success=success)

    def record_escalation(self, reason: str):
        """Tracks conversational escalations to human support agents."""
        ESCALATIONS_TOTAL.labels(reason=reason).inc()
        logger.warn("Support escalation event tracked", reason=reason)

    def get_summary(self) -> Dict[str, Any]:
        """Provides an aggregated telemetry summary for dashboarding and analysis."""
        with self._lock:
            avg_latency = 0.0
            if self.call_history:
                avg_latency = sum(c["latency_seconds"] for c in self.call_history) / len(self.call_history)

            return {
                "total_calls": self.total_calls,
                "total_cost_usd": round(self.total_cost_usd, 6),
                "total_prompt_tokens": self.total_prompt_tokens,
                "total_completion_tokens": self.total_completion_tokens,
                "average_latency_seconds": round(avg_latency, 3),
                "business_actions_executed": len(self.actions_logged),
                "business_actions_success_rate": (
                    sum(1 for a in self.actions_logged if a["success"]) / len(self.actions_logged)
                    if self.actions_logged
                    else 1.0
                ),
            }


# Global tracker instance
tracker = ObservabilityTracker()
