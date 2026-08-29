# OmniGuide - Complete Project Index

**Welcome to OmniGuide!**  
A production-ready LLM-integrated customer support agent proving that language models can be safely deployed in real software systems.

---

## 🎯 Start Here

### First Time? Read These in Order
1. **[PROJECT_STATUS.md](PROJECT_STATUS.md)** ⭐ - Start here! Project overview & statistics
2. **[README.md](README.md)** - Complete user guide with examples
3. **[QUICKREF.md](QUICKREF.md)** - Quick reference for common tasks
4. **[ARCHITECTURE.md](ARCHITECTURE.md)** - System design & architecture

---

## 📚 Documentation

| Document | Purpose | Read Time |
|----------|---------|-----------|
| [PROJECT_STATUS.md](PROJECT_STATUS.md) | Project completion report, statistics, proof points | 5 min |
| [README.md](README.md) | Complete user guide, API docs, business rules | 15 min |
| [ARCHITECTURE.md](ARCHITECTURE.md) | System design, data flows, components | 10 min |
| [QUICKREF.md](QUICKREF.md) | Quick reference, code snippets, common tasks | 5 min |
| [COMPLETION_SUMMARY.md](COMPLETION_SUMMARY.md) | Detailed checklist & metrics | 5 min |

---

## 🧬 Source Code Structure

### Core Modules (omniguide/)

#### 🏗️ Foundation
- **[omniguide/__init__.py](omniguide/__init__.py)** - Package initialization
- **[omniguide/config.py](omniguide/config.py)** - Configuration & settings
- **[omniguide/models.py](omniguide/models.py)** - Domain models & Pydantic schemas

#### 💾 Data Layer
- **[omniguide/database.py](omniguide/database.py)** - Thread-safe in-memory database
- **[omniguide/policies.py](omniguide/policies.py)** - Business policies

#### 🧠 Business Logic
- **[omniguide/services.py](omniguide/services.py)** - Order operations & escalation rules
  - `OrderService.cancel_order()` - Idempotent cancellation
  - `OrderService.request_return()` - Return processing with 30-day window
  - `OrderService.request_refund()` - Refund with $100 limit
  - `EscalationEngine` - 6 explicit escalation rules

#### 🤖 LLM Integration
- **[omniguide/llm.py](omniguide/llm.py)** - Structured output extraction
  - Pydantic-based output validation
  - Robust fallback parser
  - Policy-grounded responses

#### 🎛️ Orchestration & APIs
- **[omniguide/orchestrator.py](omniguide/orchestrator.py)** - Main agent control loop
- **[omniguide/api.py](omniguide/api.py)** - FastAPI REST endpoints (9 endpoints)
- **[omniguide/cli.py](omniguide/cli.py)** - Command-line interface

#### 📊 Observability & Testing
- **[omniguide/observability.py](omniguide/observability.py)** - Telemetry & cost tracking
- **[omniguide/eval.py](omniguide/eval.py)** - Evaluation framework with 10 scenarios

### Test Suite (tests/)
- **[tests/test_models.py](tests/test_models.py)** - Schema validation (15 tests)
- **[tests/test_database.py](tests/test_database.py)** - Database operations (10 tests)
- **[tests/test_services.py](tests/test_services.py)** - Business logic (20 tests)
- **[tests/test_llm_fallback.py](tests/test_llm_fallback.py)** - LLM fallback (15 tests)
- **[tests/conftest.py](tests/conftest.py)** - Pytest configuration

---

## 🚀 Quick Start

### 1. Install & Run (2 minutes)
```bash
cd /Users/z0diac/omniguide
source .venv/bin/activate
python -m uvicorn omniguide.api:app --reload
```

### 2. Test API (in another terminal)
```bash
curl -X POST "http://localhost:8000/tickets/message" \
  -H "Content-Type: application/json" \
  -d '{"customer_id":"CUST-001","message":"Return ORDER-103"}'
```

### 3. View Documentation
Visit: http://localhost:8000/docs (Swagger UI)

### 4. Run Evaluation
```bash
python -m omniguide.cli benchmark --verbose
```

---

## 📡 API Reference

### Endpoints Summary
| Method | Path | Purpose |
|--------|------|---------|
| POST | `/tickets/message` | Send message (create/continue conversation) |
| GET | `/tickets/{ticket_id}` | Get ticket history |
| GET | `/tickets` | List all tickets |
| GET | `/orders/{order_id}` | Get order details |
| GET | `/customer/{customer_id}/orders` | List customer orders |
| GET | `/health` | Health check |
| GET | `/metrics` | Prometheus metrics |
| GET | `/telemetry/summary` | Cost/latency summary |
| POST | `/reset` | Reset database (dev only) |

**See [README.md](README.md) for full documentation**

---

## 🧪 Testing

### Run All Tests
```bash
pytest tests/ -v
```

### Run Specific Test
```bash
pytest tests/test_services.py::TestOrderServiceCancel -v
```

### With Coverage
```bash
pytest tests/ --cov=omniguide --cov-report=html
```

**40+ test cases covering:**
- Schema validation
- Database operations
- Business logic
- LLM fallback behavior
- Edge cases & error scenarios
- Idempotency
- Escalation rules

---

## 🎯 Core Concepts Explained

### Structured LLM Outputs
LLM responses are validated with Pydantic schemas before use:
```python
LLMIntentExtraction(
    primary_intent: UserIntent,      # CANCEL_ORDER, RETURN, etc.
    confidence: float,                # 0.0 to 1.0
    order_id: Optional[str],          # Extracted entity
    sku: Optional[str],               # Extracted entity
    reason: Optional[str],            # Why they want action
    explanation: str                  # Model's reasoning
)
```

### Deterministic Business Logic
All operations follow strict rules:
```python
# Cancel order - Only if PLACED or PROCESSING
OrderService.cancel_order("ORDER-101")

# Return item - Only within 30 days, auto-approve if < $100
OrderService.request_return("ORDER-103", "SKU-123")

# Refund - Auto-approve if < $100
OrderService.request_refund("ORDER-103", 50.0)
```

### Explicit Escalation Rules
Six coded rules determine when to escalate to humans:
1. User explicitly requests human
2. LLM detects escalation intent
3. Return requested beyond 30-day window
4. Refund exceeds $100 limit
5. State conflict (tracking vs. claim)
6. Complex conversation (5+ turns)

### Idempotent Operations
Same request key = same result, safe to retry:
```python
# First call
result = OrderService.cancel_order("ORDER-101", "key-123")

# Retry with same key = same result, no side effects
result = OrderService.cancel_order("ORDER-101", "key-123")
```

---

## 💰 Cost Tracking

System tracks every LLM call:
```bash
# View telemetry
python -m omniguide.cli status

# Or via API
curl http://localhost:8000/telemetry/summary
```

**Example output:**
```json
{
  "total_calls": 42,
  "total_tokens": 15234,
  "total_cost_usd": 0.00891,
  "average_latency_seconds": 0.876,
  "tokens_breakdown": {
    "prompt": 8234,
    "completion": 7000
  }
}
```

---

## 🔍 Key Features

### ✅ Structured Outputs
- Pydantic validation
- Automatic retry on failure
- Fallback to rule-based parser

### ✅ Deterministic Logic
- State machines for order operations
- Policy enforcement (30-day return window)
- Explicit escalation rules

### ✅ Idempotency
- Prevent double-processing
- Safe retries
- Consistent results

### ✅ Observability
- Prometheus metrics
- Cost tracking per request
- Latency histograms
- Business operation metrics

### ✅ Fallback & Resilience
- Works offline (no LLM)
- Rule-based intent extraction
- Template-based responses
- Graceful degradation

### ✅ Comprehensive Testing
- 40+ test cases
- 10 evaluation scenarios
- Edge case coverage
- Idempotency validation

---

## 🏆 What This Proves

This system demonstrates that **you CAN use LLMs in production without giving them uncontrolled authority**:

✅ **Deterministic backend** - Business logic independent of LLM  
✅ **Structured outputs** - Pydantic enforces valid responses  
✅ **Explicit escalation** - Clear rules for human involvement  
✅ **Policy enforcement** - LLM cannot override business rules  
✅ **Complete audit trail** - Every operation logged  
✅ **Comprehensive monitoring** - Cost & performance tracked  
✅ **Graceful fallback** - Works offline with rule-based parser  
✅ **Idempotent operations** - Safe to retry without side effects  

---

## 📊 Project Stats

| Metric | Value |
|--------|-------|
| Code Lines | 2,400+ |
| Test Lines | 700+ |
| Documentation | 1,500+ |
| Python Modules | 10 |
| API Endpoints | 9 |
| Test Cases | 40+ |
| Evaluation Scenarios | 10 |
| Escalation Rules | 6 |
| Business Operations | 3 |
| Pydantic Models | 15+ |

---

## 🔗 File Dependencies

```
config.py ← settings
    ↓
models.py ← domain objects
    ↓
database.py + policies.py ← data layer
    ↓
services.py ← business logic
    ↓
llm.py + observability.py ← external integration
    ↓
orchestrator.py ← control loop
    ↓
api.py + cli.py + eval.py ← user-facing
    ↓
tests/* ← validation
```

---

## 🚀 Deployment

### Development
```bash
python -m uvicorn omniguide.api:app --reload
```

### Production
```bash
python -m uvicorn omniguide.api:app --host 0.0.0.0 --port 8000 --workers 4
```

**See [README.md](README.md) for production checklist**

---

## 📞 Need Help?

### Questions?
- **"How do I...?"** → See [QUICKREF.md](QUICKREF.md)
- **"How does it work?"** → See [ARCHITECTURE.md](ARCHITECTURE.md)
- **"What's implemented?"** → See [PROJECT_STATUS.md](PROJECT_STATUS.md)
- **"Show me code"** → See [tests/](tests/) directory

### Common Tasks
- Start API: `python -m uvicorn omniguide.api:app --reload`
- Run tests: `pytest tests/ -v`
- Run benchmarks: `python -m omniguide.cli benchmark --verbose`
- Check status: `python -m omniguide.cli status`
- Reset database: `python -m omniguide.cli reset`

### API Docs
Visit http://localhost:8000/docs when server is running

---

## ✅ Completion Checklist

- [x] Core domain models
- [x] Deterministic business services
- [x] Idempotency store
- [x] LLM integration with fallback
- [x] Escalation rules (6 explicit rules)
- [x] Orchestrator control loop
- [x] REST API (9 endpoints)
- [x] Telemetry & cost tracking
- [x] Prometheus metrics
- [x] CLI tools
- [x] Evaluation framework (10 scenarios)
- [x] Comprehensive tests (40+ cases)
- [x] Complete documentation

---

## 🎓 Learning Path

### For Users
1. Read [README.md](README.md)
2. Try API examples in [QUICKREF.md](QUICKREF.md)
3. Explore [PROJECT_STATUS.md](PROJECT_STATUS.md)

### For Developers
1. Review [ARCHITECTURE.md](ARCHITECTURE.md)
2. Study [omniguide/services.py](omniguide/services.py) (business logic)
3. Review [omniguide/llm.py](omniguide/llm.py) (LLM integration)
4. Explore [tests/](tests/) (usage examples)
5. Check [omniguide/orchestrator.py](omniguide/orchestrator.py) (control flow)

### For DevOps
1. Check [PROJECT_STATUS.md](PROJECT_STATUS.md) deployment section
2. Review [omniguide/observability.py](omniguide/observability.py)
3. Set up monitoring with `/metrics` endpoint
4. Configure `.env` for production

---

## 📝 Last Updated

**Date**: August 17, 2026  
**Status**: ✅ Complete & Production Ready  
**Files**: 27 (code, tests, documentation)  
**Lines**: 4,600+ (code + tests + docs)  

---

## 🎉 Ready to Go!

Everything you need is here:
- ✅ Complete source code
- ✅ Comprehensive tests
- ✅ Full documentation
- ✅ CLI tools
- ✅ REST API
- ✅ Evaluation framework

**Start with [PROJECT_STATUS.md](PROJECT_STATUS.md)** → then explore what interests you!

---

**OmniGuide - Deterministic LLM Agent Architecture**  
*Proving that language models can be safely deployed in real software systems*

🚀 Happy coding! 🚀
