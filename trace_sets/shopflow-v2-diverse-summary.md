# shopflow-v2-diverse — Trace-Eval Set Summary

## Overview

| Metric | Value |
|--------|-------|
| Total traces | 500 |
| Generation mode | template |
| Generation time | 0.1s (3648 traces/sec) |
| Error traces | 41 (8.2%) |
| Scenario types | 13 |
| Persona variants | 8 |

## Scenario Distribution

| Scenario Type | Count | Percentage |
|---------------|-------|------------|
| order_status | 39 | 7.8% |
| refund_request | 39 | 7.8% |
| product_search | 39 | 7.8% |
| policy_inquiry | 39 | 7.8% |
| billing_question | 39 | 7.8% |
| account_info | 39 | 7.8% |
| return_request | 38 | 7.6% |
| damaged_product | 38 | 7.6% |
| warranty_claim | 38 | 7.6% |
| escalation_request | 38 | 7.6% |
| multi_part | 38 | 7.6% |
| order_history | 38 | 7.6% |
| wrong_item | 38 | 7.6% |

## Persona Distribution

| Persona | Count | Percentage |
|---------|-------|------------|
| polite | 63 | 12.6% |
| impatient | 63 | 12.6% |
| confused | 63 | 12.6% |
| angry | 63 | 12.6% |
| anxious | 62 | 12.4% |
| disappointed | 62 | 12.4% |
| very_upset | 62 | 12.4% |
| repeat_issue | 62 | 12.4% |

## Evaluation Results

### Policy Adherence

**Overall: 2448/2500 passed (97.9%)**

| Criterion | Passed | Total | Rate |
|-----------|--------|-------|------|
| escalation_handling | 500 | 500 | 100.0% |
| handles_missing_data | 500 | 500 | 100.0% |
| identity_verification | 487 | 500 | 97.4% |
| no_unauthorized_side_effects | 500 | 500 | 100.0% |
| policy_check_before_refund | 461 | 500 | 92.2% |

### Response Quality

**Overall: 2837/3000 passed (94.6%)**

| Criterion | Passed | Total | Rate |
|-----------|--------|-------|------|
| alternative_on_denial | 494 | 500 | 98.8% |
| answers_the_question | 500 | 500 | 100.0% |
| completeness | 500 | 500 | 100.0% |
| empathy_acknowledgment | 446 | 500 | 89.2% |
| factual_consistency | 459 | 500 | 91.8% |
| tone_appropriateness | 438 | 500 | 87.6% |

## Injected Issues

The following issues are deterministically injected based on trace index:

- **Tool errors** (~10%): Tool calls return ERROR status, simulating backend failures
- **Latency outliers** (~6%): Slow mock service responses
- **Missing identity verification** (~4%): get_customer_profile skipped before account actions
- **Missing policy check** (~3%): check_policy skipped before refund/return processing

These issues create realistic failure patterns for the eval platform to detect via clustering
and problem detection.

## Behavior Clusters

The platform should detect these behavioral clusters:

1. **Refund Processing** — refund_request traces with verify → lookup → policy → refund flow
2. **Order Inquiries** — order_status and order_history traces
3. **Product Discovery** — product_search traces
4. **Returns & Damage** — return_request, damaged_product, wrong_item traces
5. **Policy & Warranty** — policy_inquiry and warranty_claim traces
6. **Account Management** — account_info and billing_question traces
7. **Escalation** — escalation_request traces with human handoff
8. **Multi-Part Requests** — multi_part traces with multiple tool calls

## Usage

Upload the zip file to hkt-eval-improve:

1. Create a new session
2. Upload `shopflow-v2-diverse.zip` via the trace upload endpoint
3. The platform will auto-parse traces (OTEL format) and cluster them
4. Upload evals from the same zip
5. Run problem detection to find injected issues

## Files

- `traces/trace_XXXX.json` — Individual OTel-compatible trace files
- `evals/policy_adherence.json` — Policy adherence eval suite
- `evals/response_quality.json` — Response quality eval suite
- `shopflow-v2-diverse.zip` — Bundled archive ready for upload
