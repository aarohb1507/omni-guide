# OmniGuide: Deterministic AI Support Agent for E-Commerce

## 🎯 Vision

OmniGuide is an enterprise-grade AI support agent that proves **I know how to use an LLM inside a real software system without giving the model uncontrolled authority.**

The system embodies a fundamental architectural principle:
> **Let the model interpret; let deterministic software enforce.**

## 🏗️ Architecture

```
User
  ↓
 UI (REST API / Web)
  ↓
Python Agent Layer
  ↓
LLM (Structured Intent Extraction)
  ↓
Validated Structured Intent
  ↓
State Checks & Deterministic Business Logic
  ↓
Idempotent Database Operations
  ↓
Result
  ↓
Human Escalation (when required)
```

## 🔑 Core Design Principles

### 1. **Structured Intent Extraction**
- The LLM ONLY produces structured JSON outputs using Pydantic schemas
- Intent is validated before execution
- Fallback rule-based parser ensures offline operation

### 2. **Deterministic Business Services**
- Order operations are idempotent (same request, same result)
- State transitions follow explicit, verifiable rules
- All mutations are logged and auditable

### 3. **Human-in-the-Loop Escalation**
- Deterministic escalation rules decide when human intervention is needed
- Examples:
  - Return window expired (> 30 days)
  - High-value refunds (> $100)
  - Complex conversations (5+ turns)
  - Explicit user request
  - State conflicts (tracking says delivered, customer says not received)

### 4. **Policy-Grounded Responses**
- All conversational responses are grounded in verified policies
- The model cannot contradict or override business rules
- Escalations are explicit and documented

## 📦 Project Structure

```
omniguide/
├── omniguide/
│   ├── __init__.py                 # Package initialization
│   ├── config.py                   # Settings & environment config
│   ├── models.py                   # Pydantic schemas & domain models
│   ├── database.py                 # In-memory database with seed data
│   ├── services.py                 # Deterministic business logic & escalation engine
│   ├── policies.py                 # Policy documents (returns, shipping, cancellation)
│   ├── llm.py                      # LLM client with structured output & fallback
│   ├── orchestrator.py             # Agent orchestrator (main control loop)
│   ├── observability.py            # Telemetry, metrics, cost tracking
│   ├── api.py                      # FastAPI REST endpoints
│   ├── eval.py                     # Evaluation scenarios & benchmark runner
│   └── cli.py                      # CLI commands (benchmark, status, reset)
├── tests/
│   ├── conftest.py                 # Pytest configuration
│   ├── test_models.py              # Schema & model tests
│   ├── test_database.py            # Database operation tests
│   ├── test_services.py            # Business logic tests
│   └── test_llm_fallback.py        # LLM fallback behavior tests
├── pyproject.toml                  # Project dependencies
├── .env.example                    # Environment variables template
└── README.md                       # This file
```

## 🚀 Getting Started

### Installation

1. **Clone and navigate:**
   ```bash
   cd /Users/z0diac/omniguide
   ```

2. **Create virtual environment:**
   ```bash
   python3.13 -m venv .venv
   source .venv/bin/activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -e ".[dev]"
   ```

4. **Configure environment:**
   ```bash
   cp .env.example .env
   # Edit .env with your OpenAI API key and settings
   ```

### Running the API Server

```bash
# Development mode (auto-reload)
python -m uvicorn omniguide.api:app --reload

# Production mode
python -m uvicorn omniguide.api:app --host 0.0.0.0 --port 8000
```

The API will be available at `http://localhost:8000`
- 📚 API Documentation: `http://localhost:8000/docs`
- Metrics Endpoint: `http://localhost:8000/metrics`

### API Endpoints

#### Conversation Management
- **POST** `/tickets/message` - Send message to agent, create/continue ticket
- **GET** `/tickets/{ticket_id}` - Retrieve ticket history
- **GET** `/tickets` - List all tickets (filter by customer_id)

#### Order Information
- **GET** `/orders/{order_id}` - Get order details
- **GET** `/customer/{customer_id}/orders` - List customer's orders

#### Telemetry
- **GET** `/health` - Health check
- **GET** `/metrics` - Prometheus metrics
- **GET** `/telemetry/summary` - Cost/latency summary

#### System Management
- **POST** `/reset` - Reset database to seed state (dev/test only)

### Example API Usage

```bash
# Send a message to the agent
curl -X POST "http://localhost:8000/tickets/message" \
  -H "Content-Type: application/json" \
  -d '{
    "customer_id": "CUST-001",
    "message": "Can I get a refund for ORDER-103?"
  }'

# Response includes ticket_id, agent message, escalation status
```

## 🧪 Testing

### Run All Tests
```bash
pytest tests/ -v
```

### Run Specific Test File
```bash
pytest tests/test_services.py -v
```

### Run with Coverage
```bash
pytest tests/ --cov=omniguide --cov-report=html
```

### Test Categories
- `test_models.py` - Schema validation
- `test_database.py` - CRUD operations & idempotency
- `test_services.py` - Business logic & escalation rules
- `test_llm_fallback.py` - Intent extraction & response generation (offline mode)

## 📊 Evaluation & Benchmarking

### Run Full Benchmark

```bash
# Run all 10 evaluation scenarios
python -m omniguide.cli benchmark

# Run specific scenario
python -m omniguide.cli benchmark --scenario eval_001

# Verbose output with detailed results
python -m omniguide.cli benchmark --verbose

# Save results to file
python -m omniguide.cli benchmark --output results.json
```

### List Available Scenarios

```bash
python -m omniguide.cli list-scenarios
```

### Evaluation Scenarios (10 Total)

1. **eval_001**: Check order status (happy path)
2. **eval_002**: Cancel order (before shipment)
3. **eval_003**: Return request (auto-approved, within window, < $100)
4. **eval_004**: Return request (expired window - escalate)
5. **eval_005**: Return request (high value $250 - escalate)
6. **eval_006**: Refund request (auto-approved)
7. **eval_007**: Policy inquiry
8. **eval_008**: Explicit human escalation request
9. **eval_009**: Complex multi-turn conversation (escalates at 5+ turns)
10. **eval_010**: Order not found

### Success Criteria

Each scenario is evaluated on:
- ✅ **Correct intent extraction** (USER intent matches expected)
- ✅ **Proper escalation decision** (escalates only when required)
- ✅ **Deterministic state transitions** (order status changes correctly)
- ✅ **Idempotency verification** (same request = same result)

## 💰 Cost & Telemetry

OmniGuide tracks:
- **LLM API calls** and token usage (prompt + completion)
- **Latency** per API call (P50, P90, P99 available via Prometheus)
- **Cost** per model (gpt-4o-mini pricing: $0.15/1M prompt, $0.60/1M completion)
- **Business operations** (success rate of deterministic services)
- **Escalations** (count by reason)

### View Telemetry Summary

```bash
python -m omniguide.cli status

# Or as JSON
python -m omniguide.cli status --json
```

### Prometheus Metrics

All metrics exposed at `/metrics` endpoint for integration with Prometheus/Grafana:
- `omniguide_llm_calls_total` - Total LLM API calls
- `omniguide_llm_latency_seconds` - Histogram of API latencies
- `omniguide_llm_tokens_total` - Token consumption (prompt + completion)
- `omniguide_llm_cost_usd` - Cumulative cost
- `omniguide_system_actions_total` - Deterministic operations executed
- `omniguide_escalations_total` - Escalations by reason

## 🔄 Conversation Flow

### Step 1: Message Received
- User sends message to agent
- Ticket is created or retrieved

### Step 2: Intent Extraction
- LLM produces structured `LLMIntentExtraction` JSON
- Intent validated against schema
- Fallback parser used if LLM unavailable

### Step 3: Escalation Check
- 6 deterministic rules evaluated
- Escalation decision made before any state mutation

### Step 4: Action Execution
- **If escalating**: Ticket marked as escalated, human notified
- **If not escalating**: Business service invoked (cancel/return/refund/info)
- All operations are idempotent

### Step 5: Response Generation
- Conversational response grounded in policies and order context
- Cost/latency tracked
- Response sent to user

## 🛡️ Business Rules

### Order Cancellation
- ✅ Allowed: Status = `PLACED` or `PROCESSING`
- ❌ Rejected: Status = `SHIPPED` or `DELIVERED`
- Use standard return process for shipped orders

### Return Requests
- ✅ **Auto-approved**: Delivered within 30 days AND item value ≤ $100
- ⚠️ **Requires escalation**: Outside 30-day window OR value > $100
- 📋 Generate prepaid return label automatically

### Refund Requests
- ✅ **Auto-approved**: Amount ≤ $100
- ⚠️ **Requires escalation**: Amount > $100
- Refunds processed to original payment method

### Escalation Rules
1. **Explicit request**: User asks for human, supervisor, agent, etc.
2. **Expired return window**: Attempt to return after 30 days
3. **High-value refund**: Refund amount exceeds $100 threshold
4. **State conflict**: Tracking says delivered, customer says not received
5. **Complex conversation**: 5+ user messages without resolution
6. **Out-of-domain**: Query not related to orders/returns/refunds

## 🧠 Fallback Behavior (Offline Mode)

When OpenAI API is unavailable:

1. **Intent Extraction**: Rule-based regex parser
   - Order ID extraction: `ORDER-\d+`
   - SKU extraction: `SKU-[A-Z0-9-]+`
   - Intent classification: Keywords match (cancel, return, refund, etc.)

2. **Response Generation**: Template-based responses
   - Grounded in policies and order context
   - Maintains conversational tone
   - Suggests escalation when appropriate

This ensures OmniGuide remains functional even without LLM access.

## 📋 Database Seed Data

The system includes 6 pre-populated orders for testing:

| Order ID | Customer | Status | Amount | Notes |
|----------|----------|--------|--------|-------|
| ORDER-101 | CUST-001 | PLACED | $45.00 | Cancelable |
| ORDER-102 | CUST-001 | SHIPPED | $89.00 | In transit |
| ORDER-103 | CUST-001 | DELIVERED | $29.99 | Within 30-day window, auto-approvable |
| ORDER-104 | CUST-001 | DELIVERED | $50.00 | Outside 30-day window (42 days old) |
| ORDER-105 | CUST-002 | DELIVERED | $250.00 | High value, requires escalation |
| ORDER-106 | CUST-001 | CANCELLED | $15.00 | Already cancelled |

## 📚 Key Dependencies

- **FastAPI** - REST API framework
- **Pydantic** - Data validation & settings
- **OpenAI** - LLM structured output API
- **Prometheus** - Metrics & observability
- **Structlog** - Structured logging
- **Pytest** - Testing framework
- **Click** - CLI framework

## 🎓 What This Project Demonstrates

✅ **Structured LLM outputs** - Using Pydantic for validated schemas  
✅ **Intent extraction** - Robust parsing with fallback behavior  
✅ **Deterministic state machines** - Verifiable business logic  
✅ **Idempotency** - Same request always produces same result  
✅ **Human escalation** - Rules-based routing to human agents  
✅ **Policy enforcement** - LLM constrained by business rules  
✅ **Observability** - Cost, latency, and success metrics  
✅ **Evaluation dataset** - 10 comprehensive test scenarios  
✅ **Comprehensive testing** - Unit + integration test coverage  
✅ **Production readiness** - Error handling, logging, monitoring  

## 🚀 Next Steps / Future Work

- [ ] Web UI frontend (React/Vue)
- [ ] Agent reasoning traces (intermediate steps/reasoning)
- [ ] Function calling with actual payment processor APIs
- [ ] Multi-language support
- [ ] Advanced analytics dashboard
- [ ] A/B testing framework
- [ ] Fine-tuning evaluation metrics
- [ ] Rate limiting & quota management

## 📝 License

This project is provided as-is for educational and demonstration purposes.

---

**Created**: 2026-08-17  
**Status**: ✅ Core System Complete - Ready for Evaluation  
**Philosophy**: *Let the model interpret; let deterministic software enforce.*
# omni-guide
