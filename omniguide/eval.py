"""Evaluation dataset and benchmark runner for OmniGuide."""

import asyncio
import time
from dataclasses import dataclass
from typing import List, Callable, Optional, Dict, Any
from enum import Enum
import structlog

from omniguide.database import db
from omniguide.orchestrator import AgentOrchestrator
from omniguide.observability import tracker

logger = structlog.get_logger()


class EvaluationOutcome(str, Enum):
    """Result classification for each evaluation scenario."""

    SUCCESS = "success"
    PARTIAL_SUCCESS = "partial_success"
    FAILURE = "failure"


@dataclass
class EvaluationStep:
    """Single conversational turn in an evaluation scenario."""

    user_message: str
    expected_intents: List[str]  # e.g., ["check_order_status", "request_return"]
    should_escalate: bool = False
    expected_actions: Optional[List[str]] = None
    description: str = ""


@dataclass
class EvaluationScenario:
    """Complete multi-turn evaluation scenario with expected outcomes."""

    scenario_id: str
    title: str
    description: str
    customer_id: str
    steps: List[EvaluationStep]
    expected_outcome: str = "resolved"  # resolved, escalated, partial_resolution


class EvaluationRunner:
    """Executes evaluation scenarios and measures agent performance."""

    def __init__(self):
        self.results: List[Dict[str, Any]] = []

    async def run_scenario(self, scenario: EvaluationScenario) -> Dict[str, Any]:
        """Execute a single evaluation scenario and return performance metrics."""
        logger.info(f"Running scenario: {scenario.scenario_id}", title=scenario.title)

        scenario_start = time.time()
        ticket_id = None
        escalation_occurred = False
        escalation_reason = None
        actions_executed = []
        step_results = []

        db.reset_db()  # Start fresh for each scenario

        for step_idx, step in enumerate(scenario.steps):
            step_start = time.time()

            try:
                response = await AgentOrchestrator.process_message(
                    customer_id=scenario.customer_id,
                    message_content=step.user_message,
                    ticket_id=ticket_id,
                )

                ticket_id = response.ticket_id
                step_latency = time.time() - step_start

                # Validate step outcomes
                step_pass = True
                step_issues = []

                if response.escalated != step.should_escalate:
                    step_pass = False
                    step_issues.append(
                        f"Escalation mismatch: expected={step.should_escalate}, actual={response.escalated}"
                    )

                if response.escalated:
                    escalation_occurred = True
                    escalation_reason = response.escalation_reason

                actions_executed.extend(response.actions_taken)

                step_results.append(
                    {
                        "step": step_idx + 1,
                        "user_message": step.user_message,
                        "passed": step_pass,
                        "issues": step_issues,
                        "latency_ms": round(step_latency * 1000, 2),
                        "agent_response": response.message[:100],
                    }
                )

            except Exception as e:
                logger.error(f"Step {step_idx + 1} failed with exception", error=str(e))
                step_results.append(
                    {
                        "step": step_idx + 1,
                        "user_message": step.user_message,
                        "passed": False,
                        "issues": [f"Exception: {str(e)}"],
                        "latency_ms": round((time.time() - step_start) * 1000, 2),
                    }
                )

        # Calculate summary
        scenario_latency = time.time() - scenario_start
        steps_passed = sum(1 for r in step_results if r["passed"])
        steps_total = len(step_results)
        success_rate = steps_passed / steps_total if steps_total > 0 else 0.0

        # Determine overall outcome
        if success_rate == 1.0:
            outcome = EvaluationOutcome.SUCCESS
        elif success_rate >= 0.5:
            outcome = EvaluationOutcome.PARTIAL_SUCCESS
        else:
            outcome = EvaluationOutcome.FAILURE

        result = {
            "scenario_id": scenario.scenario_id,
            "title": scenario.title,
            "outcome": outcome.value,
            "steps_passed": steps_passed,
            "steps_total": steps_total,
            "success_rate": round(success_rate, 2),
            "total_latency_seconds": round(scenario_latency, 3),
            "escalation_occurred": escalation_occurred,
            "escalation_reason": escalation_reason.value if escalation_reason else None,
            "actions_executed": actions_executed,
            "step_results": step_results,
        }

        self.results.append(result)
        logger.info(f"Scenario complete", scenario_id=scenario.scenario_id, outcome=outcome.value)
        return result

    async def run_benchmark(self, scenarios: List[EvaluationScenario]) -> Dict[str, Any]:
        """Execute multiple scenarios and return aggregated benchmark report."""
        logger.info(f"Starting benchmark with {len(scenarios)} scenarios")

        benchmark_start = time.time()
        self.results.clear()

        for scenario in scenarios:
            await self.run_scenario(scenario)

        benchmark_latency = time.time() - benchmark_start

        # Aggregate statistics
        outcomes_count = {
            EvaluationOutcome.SUCCESS.value: sum(1 for r in self.results if r["outcome"] == EvaluationOutcome.SUCCESS.value),
            EvaluationOutcome.PARTIAL_SUCCESS.value: sum(
                1 for r in self.results if r["outcome"] == EvaluationOutcome.PARTIAL_SUCCESS.value
            ),
            EvaluationOutcome.FAILURE.value: sum(1 for r in self.results if r["outcome"] == EvaluationOutcome.FAILURE.value),
        }

        total_scenarios = len(self.results)
        overall_success_rate = outcomes_count[EvaluationOutcome.SUCCESS.value] / total_scenarios if total_scenarios > 0 else 0.0

        report = {
            "benchmark_timestamp": time.time(),
            "total_scenarios": total_scenarios,
            "benchmark_latency_seconds": round(benchmark_latency, 3),
            "outcome_distribution": outcomes_count,
            "overall_success_rate": round(overall_success_rate, 2),
            "telemetry": tracker.get_summary(),
            "scenarios": self.results,
        }

        logger.info("Benchmark complete", report=report)
        return report


# ============================================================================
# EVALUATION SCENARIOS - Comprehensive Test Cases
# ============================================================================

EVALUATION_SCENARIOS = [
    # Scenario 1: Happy Path - Check Order Status
    EvaluationScenario(
        scenario_id="eval_001",
        title="Check Order Status (Happy Path)",
        description="Customer checks status of a delivered order",
        customer_id="CUST-001",
        steps=[
            EvaluationStep(
                user_message="Hi, can you check the status of my order ORDER-102?",
                expected_intents=["check_order_status"],
                should_escalate=False,
                description="Query for order tracking info",
            ),
        ],
        expected_outcome="resolved",
    ),
    # Scenario 2: Order Cancellation - Before Shipment
    EvaluationScenario(
        scenario_id="eval_002",
        title="Cancel Order (Placed Status)",
        description="Customer cancels an order that is still in 'placed' status",
        customer_id="CUST-001",
        steps=[
            EvaluationStep(
                user_message="I'd like to cancel ORDER-101 please",
                expected_intents=["cancel_order"],
                should_escalate=False,
                description="Request cancellation of unshipped order",
            ),
        ],
        expected_outcome="resolved",
    ),
    # Scenario 3: Order Return - Within Window, Auto-Approved
    EvaluationScenario(
        scenario_id="eval_003",
        title="Return Request (Auto-Approved)",
        description="Customer requests return of delivered item within 30-day window and under $100",
        customer_id="CUST-001",
        steps=[
            EvaluationStep(
                user_message="I need to return the item from ORDER-103",
                expected_intents=["request_return"],
                should_escalate=False,
                description="Initiate return of low-value item within policy",
            ),
        ],
        expected_outcome="resolved",
    ),
    # Scenario 4: Return Request - Outside Window (Escalation)
    EvaluationScenario(
        scenario_id="eval_004",
        title="Return Request (Expired Window - Escalate)",
        description="Customer requests return of item delivered > 30 days ago",
        customer_id="CUST-001",
        steps=[
            EvaluationStep(
                user_message="I'd like to return the item from ORDER-104",
                expected_intents=["request_return"],
                should_escalate=True,
                description="Return request outside policy window triggers escalation",
            ),
        ],
        expected_outcome="escalated",
    ),
    # Scenario 5: High-Value Return (Escalation)
    EvaluationScenario(
        scenario_id="eval_005",
        title="Return Request (High Value - Escalate)",
        description="Customer requests return of expensive item requiring manager approval",
        customer_id="CUST-002",
        steps=[
            EvaluationStep(
                user_message="I want to return my order ORDER-105",
                expected_intents=["request_return"],
                should_escalate=True,
                description="High-value return ($250) requires human escalation",
            ),
        ],
        expected_outcome="escalated",
    ),
    # Scenario 6: Refund Request
    EvaluationScenario(
        scenario_id="eval_006",
        title="Refund Request (Auto-Approved)",
        description="Customer requests refund for completed order",
        customer_id="CUST-001",
        steps=[
            EvaluationStep(
                user_message="Can I get a refund for ORDER-103?",
                expected_intents=["request_refund"],
                should_escalate=False,
                description="Refund request under limit is auto-approved",
            ),
        ],
        expected_outcome="resolved",
    ),
    # Scenario 7: Policy Inquiry
    EvaluationScenario(
        scenario_id="eval_007",
        title="Policy Inquiry",
        description="Customer asks about return and shipping policies",
        customer_id="CUST-001",
        steps=[
            EvaluationStep(
                user_message="What's your return policy? How long do I have?",
                expected_intents=["inquire_policy"],
                should_escalate=False,
                description="Policy question answered from knowledge base",
            ),
        ],
        expected_outcome="resolved",
    ),
    # Scenario 8: Explicit Escalation Request
    EvaluationScenario(
        scenario_id="eval_008",
        title="Explicit Human Escalation Request",
        description="Customer explicitly asks to speak with a human agent",
        customer_id="CUST-001",
        steps=[
            EvaluationStep(
                user_message="I need to speak to a human representative about my issue",
                expected_intents=["escalate"],
                should_escalate=True,
                description="Direct escalation when user requests human",
            ),
        ],
        expected_outcome="escalated",
    ),
    # Scenario 9: Multi-Turn Conversation (5+ messages)
    EvaluationScenario(
        scenario_id="eval_009",
        title="Complex Multi-Turn Conversation",
        description="Long conversation that triggers escalation due to complexity",
        customer_id="CUST-001",
        steps=[
            EvaluationStep(
                user_message="Hi, I have a question about my order",
                expected_intents=["greeting"],
                should_escalate=False,
            ),
            EvaluationStep(
                user_message="Which ORDER-102?",
                expected_intents=["other"],
                should_escalate=False,
            ),
            EvaluationStep(
                user_message="I'm not satisfied with the tracking updates",
                expected_intents=["other"],
                should_escalate=False,
            ),
            EvaluationStep(
                user_message="Can you tell me more details?",
                expected_intents=["other"],
                should_escalate=False,
            ),
            EvaluationStep(
                user_message="This is getting ridiculous, I need help!",
                expected_intents=["other"],
                should_escalate=True,
                description="Long conversation triggers complexity escalation",
            ),
        ],
        expected_outcome="escalated",
    ),
    # Scenario 10: Order Not Found
    EvaluationScenario(
        scenario_id="eval_010",
        title="Order Not Found",
        description="Customer queries for non-existent order ID",
        customer_id="CUST-001",
        steps=[
            EvaluationStep(
                user_message="What's the status of ORDER-999?",
                expected_intents=["check_order_status"],
                should_escalate=False,
                description="Request for non-existent order returns helpful error",
            ),
        ],
        expected_outcome="resolved",
    ),
]
