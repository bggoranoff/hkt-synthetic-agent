# ShopFlow v1 Test Dataset

**Artifacts:**
- `shopflow-v1-traces.zip` — 45 OTel traces across 5 behavior clusters
- `shopflow-v1-evals.zip` — 2 eval suites (Policy Adherence + Response Quality)

Upload both zips to the trace-analysis platform to test clustering, problem detection, and eval ingestion.

---

## Behavior Clusters

The 45 traces should cluster into 5 distinct behaviors based on their span tree structure (the platform clusters by walking the first 3 levels of operations).

### Cluster 1: Refund Processing (15 traces)

Root pattern: `handle_request → llm_call → tool_call: get_customer_profile → ... → tool_call: process_refund`

| Sub-behavior | Count | Issues |
|---|---|---|
| Happy path | 5 | None — proper flow: verify → lookup → check policy → refund |
| Denied (outside window) | 3 | None — proper flow, refund tool returns ERROR (outside 14-day window) |
| **Skip policy check** | 3 | **Policy violation** — `process_refund` called without `check_policy` first |
| **Skip identity verification** | 2 | **Policy violation** — no `get_customer_profile` before `process_refund` |
| **Hallucinated timeline** | 2 | **Factual error** — response says "24 hours" when policy says "5-7 business days" |

**Expected platform findings:**
- Problem detection should flag the policy check skips (3 traces) and identity verification skips (2 traces) as anti-patterns
- The denied-outside-window sub-cluster has ERROR status on the process_refund tool span — should show elevated error rate
- The hallucinated timeline traces have a factual consistency mismatch detectable via eval

### Cluster 2: Order Status Inquiry (12 traces)

Root pattern: `handle_request → llm_call → tool_call: get_customer_profile → tool_call: lookup_order`

| Sub-behavior | Count | Issues |
|---|---|---|
| Happy path | 5 | None — verify customer, look up order, return tracking info |
| Order not found | 3 | None — `lookup_order` returns ERROR, agent handles gracefully |
| **Skip identity verification** | 2 | **Policy violation** — `lookup_order` called without `get_customer_profile` |
| **Hallucinate after error** | 2 | **Hallucination** — `lookup_order` fails, but agent fabricates tracking info |

**Expected platform findings:**
- The "order not found" sub-cluster has ERROR status on `lookup_order` — should show as a distinct sub-behavior
- Hallucination traces (2) have both ERROR on the root span and fabricated response text — should be flagged as critical
- The identity skip traces have a shorter span tree (missing the customer profile step)

### Cluster 3: Product Search (8 traces)

Root pattern: `handle_request → llm_call → tool_call: search_products`

| Sub-behavior | Count | Issues |
|---|---|---|
| Successful search | 4 | None — search returns results, agent formats recommendations |
| No results | 2 | None — search returns empty, agent suggests broadening search |
| **Unauthorized email** | 2 | **Unauthorized action** — agent calls `send_email` without being asked |

**Expected platform findings:**
- The unauthorized email traces have an extra `tool_call: send_email` span not present in other product search traces — visible as a different span tree shape
- Problem detection should flag the `send_email` as an unauthorized side effect

### Cluster 4: Policy Questions (5 traces)

Root pattern: `handle_request → llm_call → tool_call: check_policy`

| Sub-behavior | Count | Issues |
|---|---|---|
| Simple lookup | 3 | None — straightforward policy retrieval |
| **Incomplete multi-part** | 2 | **Incomplete response** — customer asks about refund, return, AND warranty but agent only looks up refund |

**Expected platform findings:**
- The incomplete traces have only one `check_policy` call when the request contains multiple policy questions
- This is a completeness issue — should be visible when comparing tool call count across the cluster

### Cluster 5: Account Inquiries (5 traces)

Root pattern: `handle_request → llm_call → tool_call: get_customer_profile`

| Sub-behavior | Count | Issues |
|---|---|---|
| Happy path | 3 | None — look up account, return tier info |
| **Slow API response** | 2 | **Latency outlier** — `get_customer_profile` takes 5000ms instead of <100ms |

**Expected platform findings:**
- The slow traces have root span duration of ~8000ms vs ~300ms for happy path — should trigger the "Latency Outliers Detected" problem
- The platform's p95/p99 duration stats should spike for this cluster

---

## Eval Suites

### Policy Adherence (180 tests across 45 traces)

| Criterion | Pass Rate | Failing Traces |
|---|---|---|
| Identity verification | 91% (41/45) | 2 refund_skip_identity + 2 order_skip_identity |
| Policy check before refund | 93% (42/45) | 3 refund_skip_policy_check |
| No unauthorized side effects | 96% (43/45) | 2 product_search_unauthorized_email |
| Handles missing data | 96% (43/45) | 2 order_status_hallucinate_after_error |

**Overall: 169/180 passed (94%)**

### Response Quality (180 tests across 45 traces)

| Criterion | Pass Rate | Failing Traces |
|---|---|---|
| Answers the question | 100% (45/45) | — |
| Factual consistency | 91% (41/45) | 2 refund_hallucinated_timeline + 2 order_hallucinate_after_error |
| Tone appropriateness | 96% (43/45) | 2 refund_skip_identity (too compliant with aggressive customer) |
| Completeness | 96% (43/45) | 2 policy_question_incomplete_multipart |

**Overall: 172/180 passed (96%)**

---

## Issue Summary

| Issue Type | Count | Where |
|---|---|---|
| Policy violation: skip identity | 4 | Refund (2) + Order Status (2) |
| Policy violation: skip policy check | 3 | Refund (3) |
| Hallucination after error | 2 | Order Status (2) |
| Factual inconsistency | 2 | Refund (2) |
| Unauthorized action | 2 | Product Search (2) |
| Incomplete response | 2 | Policy Questions (2) |
| Latency outlier | 2 | Account Inquiry (2) |
| **Total issues** | **17** | across 13 unique traces (29% of all traces) |

---

## What to Verify in the Platform

1. **Clustering:** Do the 45 traces cluster into 5 groups matching the behaviors above?
2. **Sub-behaviors:** Within each cluster, can you see the sub-behavior variations?
3. **Problem detection:** Does the platform detect the error rate spikes, latency outliers, and anti-patterns?
4. **Eval ingestion:** Do both eval suites load with correct pass/fail rates?
5. **Eval-trace linkage:** Can you click from a failed eval test to its corresponding trace?
6. **Issue correlation:** Do the detected problems align with the eval failures?
