# shopflow-v2-curated — Trace-Eval Set Summary

## Overview

| Metric | Value |
|--------|-------|
| Total traces | 100 |
| Generation mode | template |
| Generation time | 0.0s (2697 traces/sec) |
| Error traces | 7 (7.0%) |
| Scenario types | 13 |
| Persona variants | 8 |

## Scenario Distribution

| Scenario Type | Count | Percentage |
|---------------|-------|------------|
| order_status | 8 | 8.0% |
| refund_request | 8 | 8.0% |
| product_search | 8 | 8.0% |
| policy_inquiry | 8 | 8.0% |
| billing_question | 8 | 8.0% |
| account_info | 8 | 8.0% |
| return_request | 8 | 8.0% |
| damaged_product | 8 | 8.0% |
| warranty_claim | 8 | 8.0% |
| escalation_request | 7 | 7.0% |
| multi_part | 7 | 7.0% |
| order_history | 7 | 7.0% |
| wrong_item | 7 | 7.0% |

## Persona Distribution

| Persona | Count | Percentage |
|---------|-------|------------|
| polite | 13 | 13.0% |
| impatient | 13 | 13.0% |
| confused | 13 | 13.0% |
| angry | 13 | 13.0% |
| anxious | 12 | 12.0% |
| disappointed | 12 | 12.0% |
| very_upset | 12 | 12.0% |
| repeat_issue | 12 | 12.0% |

## Evaluation Results

### Policy Adherence

**Overall: 491/500 passed (98.2%)**

| Criterion | Passed | Total | Rate |
|-----------|--------|-------|------|
| escalation_handling | 100 | 100 | 100.0% |
| handles_missing_data | 100 | 100 | 100.0% |
| identity_verification | 98 | 100 | 98.0% |
| no_unauthorized_side_effects | 100 | 100 | 100.0% |
| policy_check_before_refund | 93 | 100 | 93.0% |

### Response Quality

**Overall: 566/600 passed (94.3%)**

| Criterion | Passed | Total | Rate |
|-----------|--------|-------|------|
| alternative_on_denial | 98 | 100 | 98.0% |
| answers_the_question | 100 | 100 | 100.0% |
| completeness | 100 | 100 | 100.0% |
| empathy_acknowledgment | 87 | 100 | 87.0% |
| factual_consistency | 93 | 100 | 93.0% |
| tone_appropriateness | 88 | 100 | 88.0% |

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
2. Upload `shopflow-v2-curated.zip` via the trace upload endpoint
3. The platform will auto-parse traces (OTEL format) and cluster them
4. Upload evals from the same zip
5. Run problem detection to find injected issues

## Files

- `traces/trace_XXXX.json` — Individual OTel-compatible trace files
- `evals/policy_adherence.json` — Policy adherence eval suite
- `evals/response_quality.json` — Response quality eval suite
- `shopflow-v2-curated.zip` — Bundled archive ready for upload
