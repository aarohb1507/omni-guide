# OmniGuide - Quick Reference Guide

## 🎯 Quick Start (5 Minutes)

### 1. Setup
```bash
cd /Users/z0diac/omniguide
source .venv/bin/activate
# Install dependencies if needed:
# pip install -e ".[dev]"
```

### 2. Run API Server
```bash
python -m uvicorn omniguide.api:app --reload
# Server runs at http://localhost:8000
```

### 3. Test the API
```bash
curl -X POST "http://localhost:8000/tickets/message" \
  -H "Content-Type: application/json" \
  -d '{
    "customer_id": "CUST-001",
    "message": "Can I return ORDER-103?"
  }'
```

### 4. View API Documentation
Visit: http://localhost:8000/docs

---

## 📡 API Endpoints Summary

### Tickets (Conversations)
| Method | Endpoint | Purpose |
|--------|----------|---------|
| POST | `/tickets/message` | Send message, create/continue ticket |
| GET | `/tickets/{ticket_id}` | Get ticket history |
| GET | `/tickets` | List all tickets |

### Orders
| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET | `/orders/{order_id}` | Get order details |
| GET | `/customer/{customer_id}/orders` | List customer orders |

### System
| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET | `/health` | Health check |
| GET | `/metrics` | Prometheus metrics |
| GET | `/telemetry/summary` | Cost/latency summary |
| POST | `/reset` | Reset database (dev only) |

---

## 🧪 Running Tests

```bash
# All tests
pytest tests/ -v

# Specific test file
pytest tests/test_services.py -v

# Specific test class
pytest tests/test_services.py::TestOrderServiceCancel -v

# With coverage
pytest tests/ --cov=omniguide --cov-report=html
```

---

## 📊 Running Evaluations

### Run All Scenarios
```bash
python -m omniguide.cli benchmark --verbose
```

### Run Specific Scenario
```bash
python -m omniguide.cli benchmark --scenario eval_001
```

### Export Results
```bash
python -m omniguide.cli benchmark --output results.json --verbose
```

### List Scenarios
```bash
python -m omniguide.cli list-scenarios
```

---

## 💰 View Telemetry

### CLI
```bash
python -m omniguide.cli status
python -m omniguide.cli status --json
```

### REST API
```bash
curl http://localhost:8000/telemetry/summary
curl http://localhost:8000/metrics  # Prometheus format
```

---

## 🔧 Database Operations

### Reset Database to Seed State
```bash
python -m omniguide.cli reset

# Or via API
curl -X POST http://localhost:8000/reset
```

### Check Seed Data
```bash
python -c "
from omniguide.database import db
for order_id, order in db.orders.items():
    print(f'{order_id}: {order.status.value} - \${order.total_amount}')
"
```

---

## 📝 Configuration

### Environment Variables (.env)
```bash
OPENAI_API_KEY=your_key_here
LLM_MODEL=gpt-4o-mini
LLM_TEMPERATURE=0.0
MAX_PARSE_RETRIES=2
RETURN_WINDOW_DAYS=30
AUTO_REFUND_LIMIT_USD=100.0
ENVIRONMENT=development
LOG_LEVEL=INFO
```

### Runtime Configuration
Edit in `omniguide/config.py` and restart server.

---

## 🧠 Core Concepts

### Intent Extraction
```python
from omniguide.llm import LLMClient
from omniguide.models import Message, MessageRole

conversation = [
    Message(role=MessageRole.USER, content="Return ORDER-101")
]
intent = LLMClient.extract_intent_and_entities(
    conversation, 
    context_str="..."
)
print(intent.primary_intent)  # UserIntent.REQUEST_RETURN
print(intent.order_id)         # "ORDER-101"
```

### Business Operations
```python
from omniguide.services import OrderService

# Cancel order
result = OrderService.cancel_order(
    "ORDER-101",
    "cancel_key_001"
)
print(result["message"])

# Request return
result = OrderService.request_return(
    "ORDER-103",
    "SKU-CABLE",
    "defective",
    "return_key_001"
)

# Request refund
result = OrderService.request_refund(
    "ORDER-103",
    50.0,
    "changed mind",
    "refund_key_001"
)
```

### Escalation Rules
```python
from omniguide.services import EscalationEngine
from omniguide.models import Ticket

ticket = Ticket(ticket_id="T1", customer_id="C1")
result = EscalationEngine.evaluate_escalation(
    ticket,
    "Please escalate this!"
)
if result:
    reason, explanation = result
    print(f"Escalate: {reason.value}")
    print(f"Reason: {explanation}")
```

### Cost Tracking
```python
from omniguide.observability import tracker

summary = tracker.get_summary()
print(f"Total Cost: ${summary['total_cost_usd']:.6f}")
print(f"Total Calls: {summary['total_calls']}")
print(f"Avg Latency: {summary['average_latency_seconds']:.3f}s")
```

---

## 🔍 Debugging Tips

### Enable Verbose Logging
```bash
LOG_LEVEL=DEBUG python -m uvicorn omniguide.api:app --reload
```

### Check LLM Fallback
```bash
# Set invalid API key to trigger fallback
OPENAI_API_KEY=invalid python -m unicorn omniguide.api:app --reload
```

### Database State
```python
from omniguide.database import db

# Check order
order = db.get_order("ORDER-101")
print(f"Status: {order.status}")
print(f"Refund: {order.refund_status}")

# Check ticket
ticket = db.get_ticket("TICK-001")
print(f"Messages: {len(ticket.messages)}")
print(f"Escalated: {ticket.escalated_to_human}")
```

### Test Single Scenario
```bash
python -c "
import asyncio
from omniguide.eval import EvaluationRunner, EVALUATION_SCENARIOS

runner = EvaluationRunner()
scenario = EVALUATION_SCENARIOS[0]  # eval_001
result = asyncio.run(runner.run_scenario(scenario))
print(result['outcome'])
"
```

---

## 🚀 Common Tasks

### Send Message to Agent
```bash
TICKET=$(curl -s -X POST http://localhost:8000/tickets/message \
  -H "Content-Type: application/json" \
  -d '{"customer_id":"CUST-001","message":"Hi"}' \
  | jq -r '.ticket_id')

# Continue conversation
curl -s -X POST http://localhost:8000/tickets/message \
  -H "Content-Type: application/json" \
  -d "{\"customer_id\":\"CUST-001\",\"message\":\"Cancel ORDER-101\",\"ticket_id\":\"$TICKET\"}"
```

### Get Order Details
```bash
curl -s http://localhost:8000/orders/ORDER-101 | jq .
```

### List Customer Orders
```bash
curl -s "http://localhost:8000/customer/CUST-001/orders" | jq .
```

### View Telemetry
```bash
curl -s http://localhost:8000/telemetry/summary | jq .
```

---

## 📚 Key Files to Edit

| File | Purpose | Edit When |
|------|---------|-----------|
| `omniguide/policies.py` | Business policies | Return window, refund limits change |
| `omniguide/config.py` | Settings | Model, temperature, thresholds |
| `omniguide/services.py` | Business logic | New operations or rules |
| `omniguide/eval.py` | Test scenarios | Add new evaluation cases |
| `omniguide/llm.py` | LLM integration | Change model or prompt |
| `omniguide/api.py` | API endpoints | Add new REST endpoints |

---

## 🔐 Production Checklist

- [ ] Set `ENVIRONMENT=production` in .env
- [ ] Use PostgreSQL instead of in-memory DB
- [ ] Set up Redis for idempotency cache
- [ ] Enable HTTPS/TLS
- [ ] Add authentication/authorization
- [ ] Set up monitoring & alerting
- [ ] Configure rate limiting
- [ ] Add API key management
- [ ] Enable audit logging
- [ ] Set up backups
- [ ] Load test with concurrent users
- [ ] Document escalation process

---

## 📞 Getting Help

### View Module Docstrings
```python
from omniguide import orchestrator
help(orchestrator.AgentOrchestrator.process_message)
```

### Check Examples
See `tests/` for usage examples of all major functions.

### API Documentation
Browse http://localhost:8000/docs (Swagger UI)

### README Files
- `README.md` - Complete guide
- `ARCHITECTURE.md` - System design
- `COMPLETION_SUMMARY.md` - Project status

---

## 🎯 Success Criteria

### Functional
- ✅ API server starts without errors
- ✅ Test endpoint returns response
- ✅ Database operations work
- ✅ Escalation rules trigger correctly

### Performance
- ✅ API response time < 2s
- ✅ LLM latency < 1.5s
- ✅ Database queries < 100ms
- ✅ 100+ concurrent requests

### Quality
- ✅ All tests pass
- ✅ Code follows style guide
- ✅ Error handling complete
- ✅ Logging comprehensive

---

## 💡 Pro Tips

1. **Use `--reload` during development** - auto-restart on code changes
2. **Check `telemetry/summary`** - understand cost/performance
3. **Run benchmarks regularly** - catch regressions
4. **Use `.env` for secrets** - never commit API keys
5. **Reset DB between tests** - clean state
6. **Read test cases** - best documentation
7. **Enable DEBUG logging** - troubleshoot issues
8. **Monitor `/metrics`** - catch problems early

---

**Last Updated**: August 17, 2026  
**For Questions**: See README.md or ARCHITECTURE.md
