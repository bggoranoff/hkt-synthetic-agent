# shopflow-v2-scale — Trace-Eval Set Summary

## Overview

| Metric | Value |
|--------|-------|
| Total traces | 120,000 |
| Generation mode | template |
| Generation time | 41.6s (2883 traces/sec) |
| Error traces | 11,984 (10.0%) |
| Scenario types | 13 |
| Persona variants | 8 |

## Scenario Distribution

| Scenario Type | Count | Percentage |
|---------------|-------|------------|
| order_status | 9,231 | 7.7% |
| refund_request | 9,231 | 7.7% |
| product_search | 9,231 | 7.7% |
| policy_inquiry | 9,231 | 7.7% |
| billing_question | 9,231 | 7.7% |
| account_info | 9,231 | 7.7% |
| return_request | 9,231 | 7.7% |
| damaged_product | 9,231 | 7.7% |
| warranty_claim | 9,231 | 7.7% |
| escalation_request | 9,231 | 7.7% |
| multi_part | 9,230 | 7.7% |
| order_history | 9,230 | 7.7% |
| wrong_item | 9,230 | 7.7% |

## Persona Distribution

| Persona | Count | Percentage |
|---------|-------|------------|
| polite | 15,000 | 12.5% |
| impatient | 15,000 | 12.5% |
| confused | 15,000 | 12.5% |
| angry | 15,000 | 12.5% |
| anxious | 15,000 | 12.5% |
| disappointed | 15,000 | 12.5% |
| very_upset | 15,000 | 12.5% |
| repeat_issue | 15,000 | 12.5% |

## Evaluation Results

### Policy Adherence

**Overall: 586958/600000 passed (97.8%)**

| Criterion | Passed | Total | Rate |
|-----------|--------|-------|------|
| escalation_handling | 120,000 | 120,000 | 100.0% |
| handles_missing_data | 120,000 | 120,000 | 100.0% |
| identity_verification | 117,026 | 120,000 | 97.5% |
| no_unauthorized_side_effects | 120,000 | 120,000 | 100.0% |
| policy_check_before_refund | 109,932 | 120,000 | 91.6% |

### Response Quality

**Overall: 677105/720000 passed (94.0%)**

| Criterion | Passed | Total | Rate |
|-----------|--------|-------|------|
| alternative_on_denial | 118,208 | 120,000 | 98.5% |
| answers_the_question | 120,000 | 120,000 | 100.0% |
| completeness | 120,000 | 120,000 | 100.0% |
| empathy_acknowledgment | 105,881 | 120,000 | 88.2% |
| factual_consistency | 108,016 | 120,000 | 90.0% |
| tone_appropriateness | 105,000 | 120,000 | 87.5% |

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
2. Upload `shopflow-v2-scale.zip` via the trace upload endpoint
3. The platform will auto-parse traces (OTEL format) and cluster them
4. Upload evals from the same zip
5. Run problem detection to find injected issues

## Files

- `traces/trace_XXXX.json` — Individual OTel-compatible trace files
- `evals/policy_adherence.json` — Policy adherence eval suite
- `evals/response_quality.json` — Response quality eval suite
- `shopflow-v2-scale.zip` — Bundled archive ready for upload
