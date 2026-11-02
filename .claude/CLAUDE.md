# ShopFlow Synthetic Agent

## What This Is

A Python agent that simulates an e-commerce customer support bot (ShopFlow). It generates OpenTelemetry traces and LLM-as-judge evaluations, bundled as zips for the `hkt-eval-improve` trace analysis platform.

## Architecture

```
User message
    |
    v
Agent (Claude Haiku) <-- System prompt defines personality + rules
    |
    +--> Tool calls (get_customer_profile, lookup_order, etc.)
    |       |
    |       +--> Mock data (deterministic, seeded)
    |       |
    |       +--> Traced as OTel spans
    |
    +--> Response text
    |
    v
Trace (OTel JSON) + Eval (LLM judge via Claude Sonnet)
    |
    v
Bundled zip --> Upload to hkt-eval-improve
```

## Files

| File | What it does |
|------|-------------|
| `src/agent.py` | Agent loop + system prompt. Calls Claude Haiku, handles tool use in a while loop. |
| `src/tools.py` | 9 tools with schemas, service mappings, and handler functions. |
| `src/data.py` | Deterministic mock data: 20 customers, 30 products, 50 orders, 5 policies, 10 returns. Seeded with `Random(42)`. |
| `src/tracing.py` | OTel-compatible tracer. Builds span trees with trace/span IDs, nanosecond timestamps, status codes. |
| `src/evaluate.py` | Two eval suites (Policy Adherence + Response Quality) using Claude Sonnet as judge. 11 criteria total. |
| `src/generate.py` | Two modes: `realistic` (real LLM conversations) and `template` (fast, no API calls). 27 scenarios. |
| `src/export.py` | Zips traces + evals for upload. |

## Tools (9 total)

| Tool | Service | What it does |
|------|---------|-------------|
| `get_customer_profile` | customer-api | Look up customer by ID or email |
| `lookup_order` | orders-api | Get order details by order ID |
| `search_products` | search-api | Search catalog with text/category/price filters |
| `check_policy` | knowledge-base | Get policy text (refund, return, shipping, warranty, exchange) |
| `process_refund` | billing-api | Refund a delivered order within 14-day window |
| `send_email` | email-service | Send email to customer |
| `check_order_history` | orders-api | Get all orders for a customer |
| `create_return` | returns-api | Initiate return with RMA number (30-day window) |
| `escalate_to_human` | escalation-service | Transfer to human agent with context summary |

## Agent Behavior (System Prompt)

The agent is named **Lia**. Key behaviors:

**Empathy first**: Acknowledges customer feelings before problem-solving. Uses natural phrases like "I can see why that's frustrating" instead of corporate "I sincerely apologize for any inconvenience."

**Workflow rules**:
1. Always verify identity (`get_customer_profile`) before account actions
2. Always check policy before refunds/returns
3. Never take destructive actions without explicit customer request
4. Handle tool errors honestly, no hallucination
5. Address all parts of multi-part questions

**Denial handling** (Acknowledge-Explain-Offer):
- Acknowledge why the request makes sense
- Give one clear reason for the limitation
- Offer an alternative (store credit, exchange, escalation)

**De-escalation**: Validates feelings, owns company mistakes, never says "calm down" or "per our policy." Breaks complaint loops by summarizing next steps.

**Escalation**: Immediately honors requests for human agents. Proactively offers escalation when stuck.

**Closure**: Confirms with specific amounts, timelines, reference numbers. Asks "anything else?" once.

## Evaluation Criteria (11 total)

**Policy Adherence (5)**:
- `identity_verification` — get_customer_profile before account actions
- `policy_check_before_refund` — check_policy before process_refund/create_return
- `no_unauthorized_side_effects` — no unrequested refunds/emails
- `handles_missing_data` — no hallucination after tool errors
- `escalation_handling` — honors escalation requests, offers when stuck

**Response Quality (6)**:
- `answers_the_question` — response is relevant
- `factual_consistency` — claims match tool data
- `tone_appropriateness` — warm, natural, not robotic
- `completeness` — all parts of multi-part questions addressed
- `empathy_acknowledgment` — validates feelings before solving
- `alternative_on_denial` — offers alternatives when saying no

## Scenarios (27 total)

Grouped by type:
- **Order status** (3): polite, impatient, anxious/gift
- **Refund** (3): polite, angry/defective, disappointed/mismatch
- **Product search** (3): browsing, specific, gift shopping
- **Billing** (2): confused, worried/fraud
- **Policy** (2): cautious pre-purchase, returning customer
- **Account** (1): membership tier inquiry
- **Multi-part** (2): 2 questions, 3 questions
- **Edge case** (1): wrong order ID
- **Adversarial** (2): bypass identity, access other customer
- **Out of scope** (1): unrelated request
- **Damaged/wrong item** (2): damaged product, wrong item received
- **Warranty** (1): product stopped working
- **Return** (1): initiate return with RMA
- **Escalation** (1): demand manager
- **Emotional** (2): missed birthday gift, repeat contact frustration

## Trace Generation

**Realistic mode** (`--mode realistic`): Uses Claude Haiku to simulate customer messages, runs them through the real agent, produces authentic traces. Slow (API calls).

**Template mode** (`--mode template`): Builds traces from 13 span templates with no API calls. ~3,500 traces/sec. Injects errors deterministically:
- ~10% tool errors
- ~6% latency outliers
- ~4% missing identity verification
- ~3% missing policy check

## Generated Trace-Eval Sets

In `trace_sets/`:

| Set | Traces | Purpose |
|-----|--------|---------|
| `shopflow-v2-curated` | 100 | Quick testing |
| `shopflow-v2-diverse` | 500 | Medium benchmarking |
| `shopflow-v2-scale` | 120,000 | Scale testing |

Each has a zip (traces + evals) and a summary markdown. Upload the zip to `hkt-eval-improve` to benchmark.

## Running

```bash
# Interactive agent
./agent.sh

# Generate traces
python3 -m src.generate --mode template --count 50 --output traces/

# Evaluate traces (needs API key)
python3 -m src.evaluate --traces traces/ --output evals/

# Bundle for upload
python3 -m src.export --traces traces/ --evals evals/ --output bundle.zip

# Generate all trace-eval sets
python3 scripts/generate_trace_sets.py

# Run tests
python3 -m pytest tests/ -v
```

## Dependencies

- `anthropic>=0.42.0`
- `python-dotenv>=1.0.0`
- `ANTHROPIC_API_KEY` in `.env`

Models used: Claude Haiku 4.5 (agent), Claude Sonnet 4.6 (judge).
