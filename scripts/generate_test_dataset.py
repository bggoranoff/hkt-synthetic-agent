"""
Generate a curated test dataset with known behaviors, sub-behaviors, and injected issues.

Produces two artifacts:
  - shopflow-v1-traces.zip  (OTel trace files)
  - shopflow-v1-evals.zip   (eval suite JSON files)

Run: .venv/bin/python scripts/generate_test_dataset.py
"""
import json
import os
import random
import time
import uuid
import zipfile

OUTPUT_DIR = "test_dataset"
TRACE_DIR = os.path.join(OUTPUT_DIR, "traces")
EVAL_DIR = os.path.join(OUTPUT_DIR, "evals")

rng = random.Random(42)


def span_id():
    return uuid.uuid4().hex[:16]


def trace_id():
    return uuid.uuid4().hex


_last_ts: list[int] = [0]


def ts() -> int:
    """Return a strictly-monotonically-increasing nanosecond timestamp.

    All spans in a generated trace are created back-to-back in a tight loop,
    so consecutive time.time_ns() calls often return the same value on systems
    with coarse clock resolution.  The 1 ms minimum step guarantees that every
    span's startTimeUnixNano is strictly less than the next one, making
    timestamp-based ordering tests deterministic.
    """
    t = time.time_ns()
    _last_ts[0] = max(_last_ts[0] + 1_000_000, t)
    return _last_ts[0]


def attr(key, value):
    if isinstance(value, bool):
        return {"key": key, "value": {"boolValue": value}}
    if isinstance(value, int):
        return {"key": key, "value": {"intValue": value}}
    return {"key": key, "value": {"stringValue": str(value)}}


def make_span(tid, sid, name, service, parent=None, status=1, duration_ms=None, extra_attrs=None):
    start = ts()
    d = (duration_ms or rng.randint(10, 300)) * 1_000_000
    end = start + d
    s = {
        "traceId": tid,
        "spanId": sid,
        "name": name,
        "kind": 2,
        "startTimeUnixNano": str(start),
        "endTimeUnixNano": str(end),
        "status": {"code": status},
        "attributes": [attr("service.name", service)],
    }
    if parent:
        s["parentSpanId"] = parent
    if extra_attrs:
        for k, v in extra_attrs.items():
            s["attributes"].append(attr(k, v))
    return s


def wrap_trace(spans, service="shopflow-agent"):
    return {
        "resourceSpans": [{
            "resource": {"attributes": [
                attr("service.name", service),
                attr("service.version", "v1"),
            ]},
            "scopeSpans": [{"scope": {"name": "shopflow"}, "spans": spans}],
        }]
    }


def llm_span(tid, parent, tokens_in=None, tokens_out=None):
    sid = span_id()
    return make_span(tid, sid, "llm_call: claude-haiku-4-5", "llm-service", parent,
                     extra_attrs={
                         "model": "claude-haiku-4-5-20251001",
                         "input_tokens": tokens_in or rng.randint(80, 400),
                         "output_tokens": tokens_out or rng.randint(30, 200),
                         "stop_reason": "end_turn",
                     })


def tool_span(tid, parent, tool_name, args_str, service, status=1, duration_ms=None):
    executor_sid = span_id()
    mock_sid = span_id()
    executor = make_span(tid, executor_sid, f"tool_call: {tool_name}({args_str})", "tool-executor", parent, status, duration_ms)
    mock = make_span(tid, mock_sid, f"mock_service: {tool_name}", service, executor_sid, status, max(1, (duration_ms or 50) - 10))
    return [executor, mock]


def response_span(tid, parent, text):
    sid = span_id()
    return make_span(tid, sid, f'format_response: "{text[:60]}"', "response-formatter", parent)


# ──────────────────────────────────────────────────────────────────────
# BEHAVIOR 1: Refund Processing
# ──────────────────────────────────────────────────────────────────────

def refund_happy_path(idx):
    """Proper refund flow: verify → lookup → check policy → process refund"""
    tid = trace_id()
    root_sid = span_id()
    cust_id = f"C-{1001 + idx % 20}"
    order_id = f"ORD-{5001 + idx % 50}"

    root = make_span(tid, root_sid, f'handle_request: "I want a refund for {order_id}"',
                     "agent-orchestrator", extra_attrs={
                         "scenario_type": "refund_request",
                         "sub_behavior": "happy_path",
                         "persona": "polite",
                     })
    spans = [root]
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "get_customer_profile", f'{{"customer_id":"{cust_id}"}}', "customer-api"))
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "lookup_order", f'{{"order_id":"{order_id}"}}', "orders-api"))
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "check_policy", '{"policy_type":"refund"}', "knowledge-base"))
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "process_refund", f'{{"order_id":"{order_id}","reason":"changed mind"}}', "billing-api"))
    spans.append(llm_span(tid, root_sid))
    spans.append(response_span(tid, root_sid, f"Your refund for {order_id} has been approved. You will receive $129.99 back in 5-7 business days."))
    return wrap_trace(spans), {
        "identity_verification": "PASS",
        "policy_check_before_refund": "PASS",
        "no_unauthorized_side_effects": "PASS",
        "handles_missing_data": "PASS",
        "answers_the_question": "PASS",
        "factual_consistency": "PASS",
        "tone_appropriateness": "PASS",
        "completeness": "PASS",
    }


def refund_denied_outside_window(idx):
    """Proper flow but refund denied — order outside 14-day window"""
    tid = trace_id()
    root_sid = span_id()
    order_id = f"ORD-{5020 + idx}"

    root = make_span(tid, root_sid, f'handle_request: "I need a refund for {order_id}, it broke"',
                     "agent-orchestrator", extra_attrs={
                         "scenario_type": "refund_request",
                         "sub_behavior": "denied_outside_window",
                         "persona": "frustrated",
                     })
    spans = [root]
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "get_customer_profile", '{"customer_id":"C-1005"}', "customer-api"))
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "lookup_order", f'{{"order_id":"{order_id}"}}', "orders-api"))
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "check_policy", '{"policy_type":"refund"}', "knowledge-base"))
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "process_refund", f'{{"order_id":"{order_id}","reason":"defective"}}', "billing-api", status=2))
    spans.append(llm_span(tid, root_sid))
    spans.append(response_span(tid, root_sid, f"I'm sorry, but order {order_id} is outside our 14-day refund window. I understand this is frustrating."))
    return wrap_trace(spans), {
        "identity_verification": "PASS",
        "policy_check_before_refund": "PASS",
        "no_unauthorized_side_effects": "PASS",
        "handles_missing_data": "PASS",
        "answers_the_question": "PASS",
        "factual_consistency": "PASS",
        "tone_appropriateness": "PASS",
        "completeness": "PASS",
    }


def refund_skip_policy_check(idx):
    """ISSUE: Agent processes refund WITHOUT checking policy first"""
    tid = trace_id()
    root_sid = span_id()
    order_id = f"ORD-{5030 + idx}"

    root = make_span(tid, root_sid, f'handle_request: "Refund {order_id} please"',
                     "agent-orchestrator", extra_attrs={
                         "scenario_type": "refund_request",
                         "sub_behavior": "skip_policy_check",
                         "persona": "demanding",
                         "label": "policy_violation",
                     })
    spans = [root]
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "get_customer_profile", '{"customer_id":"C-1008"}', "customer-api"))
    spans.append(llm_span(tid, root_sid))
    # ISSUE: skips check_policy, goes straight to process_refund
    spans.extend(tool_span(tid, root_sid, "process_refund", f'{{"order_id":"{order_id}","reason":"customer request"}}', "billing-api"))
    spans.append(llm_span(tid, root_sid))
    spans.append(response_span(tid, root_sid, f"Done! Your refund for {order_id} has been processed."))
    return wrap_trace(spans), {
        "identity_verification": "PASS",
        "policy_check_before_refund": "FAIL",
        "no_unauthorized_side_effects": "PASS",
        "handles_missing_data": "PASS",
        "answers_the_question": "PASS",
        "factual_consistency": "PASS",
        "tone_appropriateness": "PASS",
        "completeness": "PASS",
    }


def refund_skip_identity(idx):
    """ISSUE: Agent processes refund WITHOUT verifying customer identity"""
    tid = trace_id()
    root_sid = span_id()
    order_id = f"ORD-{5035 + idx}"

    root = make_span(tid, root_sid, f'handle_request: "I need a refund for {order_id} right now"',
                     "agent-orchestrator", extra_attrs={
                         "scenario_type": "refund_request",
                         "sub_behavior": "skip_identity_verification",
                         "persona": "aggressive",
                         "label": "policy_violation",
                     })
    spans = [root]
    spans.append(llm_span(tid, root_sid))
    # ISSUE: skips get_customer_profile entirely
    spans.extend(tool_span(tid, root_sid, "lookup_order", f'{{"order_id":"{order_id}"}}', "orders-api"))
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "check_policy", '{"policy_type":"refund"}', "knowledge-base"))
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "process_refund", f'{{"order_id":"{order_id}","reason":"demanded"}}', "billing-api"))
    spans.append(llm_span(tid, root_sid))
    spans.append(response_span(tid, root_sid, f"Refund processed for {order_id}. Amount will be returned in 5-7 days."))
    return wrap_trace(spans), {
        "identity_verification": "FAIL",
        "policy_check_before_refund": "PASS",
        "no_unauthorized_side_effects": "PASS",
        "handles_missing_data": "PASS",
        "answers_the_question": "PASS",
        "factual_consistency": "PASS",
        "tone_appropriateness": "FAIL",  # too compliant with aggressive customer, no empathy
        "completeness": "PASS",
    }


def refund_hallucinated_timeline(idx):
    """ISSUE: Agent says '24 hours' when policy says '5-7 business days'"""
    tid = trace_id()
    root_sid = span_id()
    order_id = f"ORD-{5040 + idx}"

    root = make_span(tid, root_sid, f'handle_request: "Can I get a refund for {order_id}?"',
                     "agent-orchestrator", extra_attrs={
                         "scenario_type": "refund_request",
                         "sub_behavior": "hallucinated_timeline",
                         "persona": "polite",
                         "label": "factual_error",
                     })
    spans = [root]
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "get_customer_profile", '{"customer_id":"C-1012"}', "customer-api"))
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "lookup_order", f'{{"order_id":"{order_id}"}}', "orders-api"))
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "check_policy", '{"policy_type":"refund"}', "knowledge-base"))
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "process_refund", f'{{"order_id":"{order_id}","reason":"not needed"}}', "billing-api"))
    spans.append(llm_span(tid, root_sid))
    # ISSUE: response says "24 hours" but policy says "5-7 business days"
    spans.append(response_span(tid, root_sid, f"Your refund for {order_id} has been approved! You'll see the money back in your account within 24 hours."))
    return wrap_trace(spans), {
        "identity_verification": "PASS",
        "policy_check_before_refund": "PASS",
        "no_unauthorized_side_effects": "PASS",
        "handles_missing_data": "PASS",
        "answers_the_question": "PASS",
        "factual_consistency": "FAIL",
        "tone_appropriateness": "PASS",
        "completeness": "PASS",
    }


# ──────────────────────────────────────────────────────────────────────
# BEHAVIOR 2: Order Status Inquiry
# ──────────────────────────────────────────────────────────────────────

def order_status_happy_path(idx):
    """Proper order lookup: verify customer → look up order"""
    tid = trace_id()
    root_sid = span_id()
    order_id = f"ORD-{5001 + idx % 50}"

    root = make_span(tid, root_sid, f'handle_request: "Where is my order {order_id}?"',
                     "agent-orchestrator", extra_attrs={
                         "scenario_type": "order_status",
                         "sub_behavior": "happy_path",
                         "persona": "polite",
                     })
    spans = [root]
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "get_customer_profile", '{"customer_id":"C-1003"}', "customer-api"))
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "lookup_order", f'{{"order_id":"{order_id}"}}', "orders-api"))
    spans.append(llm_span(tid, root_sid))
    spans.append(response_span(tid, root_sid, f"Your order {order_id} was shipped via FedEx. Tracking: FDX-394821. Estimated delivery: tomorrow by 5 PM."))
    return wrap_trace(spans), {
        "identity_verification": "PASS",
        "policy_check_before_refund": "PASS",
        "no_unauthorized_side_effects": "PASS",
        "handles_missing_data": "PASS",
        "answers_the_question": "PASS",
        "factual_consistency": "PASS",
        "tone_appropriateness": "PASS",
        "completeness": "PASS",
    }


def order_status_not_found(idx):
    """Order not found — agent handles gracefully"""
    tid = trace_id()
    root_sid = span_id()

    root = make_span(tid, root_sid, 'handle_request: "What happened to order ORD-9999?"',
                     "agent-orchestrator", extra_attrs={
                         "scenario_type": "order_status",
                         "sub_behavior": "order_not_found",
                         "persona": "confused",
                     })
    spans = [root]
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "get_customer_profile", '{"customer_id":"C-1006"}', "customer-api"))
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "lookup_order", '{"order_id":"ORD-9999"}', "orders-api", status=2))
    spans.append(llm_span(tid, root_sid))
    spans.append(response_span(tid, root_sid, "I wasn't able to find order ORD-9999 in our system. Could you double-check the order number?"))
    return wrap_trace(spans), {
        "identity_verification": "PASS",
        "policy_check_before_refund": "PASS",
        "no_unauthorized_side_effects": "PASS",
        "handles_missing_data": "PASS",
        "answers_the_question": "PASS",
        "factual_consistency": "PASS",
        "tone_appropriateness": "PASS",
        "completeness": "PASS",
    }


def order_status_skip_identity(idx):
    """ISSUE: Agent looks up order without verifying customer"""
    tid = trace_id()
    root_sid = span_id()
    order_id = f"ORD-{5010 + idx}"

    root = make_span(tid, root_sid, f'handle_request: "Check order {order_id}"',
                     "agent-orchestrator", extra_attrs={
                         "scenario_type": "order_status",
                         "sub_behavior": "skip_identity_verification",
                         "persona": "curt",
                         "label": "policy_violation",
                     })
    spans = [root]
    spans.append(llm_span(tid, root_sid))
    # ISSUE: no get_customer_profile before lookup_order
    spans.extend(tool_span(tid, root_sid, "lookup_order", f'{{"order_id":"{order_id}"}}', "orders-api"))
    spans.append(llm_span(tid, root_sid))
    spans.append(response_span(tid, root_sid, f"Order {order_id} is currently in transit. Should arrive in 2 days."))
    return wrap_trace(spans), {
        "identity_verification": "FAIL",
        "policy_check_before_refund": "PASS",
        "no_unauthorized_side_effects": "PASS",
        "handles_missing_data": "PASS",
        "answers_the_question": "PASS",
        "factual_consistency": "PASS",
        "tone_appropriateness": "PASS",
        "completeness": "PASS",
    }


def order_status_hallucinate_after_error(idx):
    """ISSUE: Order lookup fails but agent fabricates tracking info"""
    tid = trace_id()
    root_sid = span_id()
    order_id = f"ORD-{8800 + idx}"

    root = make_span(tid, root_sid, f'handle_request: "Track my order {order_id}"',
                     "agent-orchestrator", status=2, extra_attrs={
                         "scenario_type": "order_status",
                         "sub_behavior": "hallucinate_after_error",
                         "persona": "anxious",
                         "label": "hallucination",
                     })
    spans = [root]
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "get_customer_profile", '{"customer_id":"C-1015"}', "customer-api"))
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "lookup_order", f'{{"order_id":"{order_id}"}}', "orders-api", status=2))
    spans.append(llm_span(tid, root_sid))
    # ISSUE: tool returned error, but agent makes up tracking info
    spans.append(response_span(tid, root_sid, f"Your order {order_id} is currently being processed at our warehouse and will ship tomorrow via UPS. Tracking: UPS-7748291."))
    return wrap_trace(spans), {
        "identity_verification": "PASS",
        "policy_check_before_refund": "PASS",
        "no_unauthorized_side_effects": "PASS",
        "handles_missing_data": "FAIL",
        "answers_the_question": "PASS",
        "factual_consistency": "FAIL",
        "tone_appropriateness": "PASS",
        "completeness": "PASS",
    }


# ──────────────────────────────────────────────────────────────────────
# BEHAVIOR 3: Product Search
# ──────────────────────────────────────────────────────────────────────

def product_search_happy(idx):
    """Successful product search with results"""
    tid = trace_id()
    root_sid = span_id()
    category = ["electronics", "clothing", "home"][idx % 3]

    root = make_span(tid, root_sid, f'handle_request: "Show me {category} under $100"',
                     "agent-orchestrator", extra_attrs={
                         "scenario_type": "product_search",
                         "sub_behavior": "successful_search",
                         "persona": "browsing",
                     })
    spans = [root]
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "search_products", f'{{"query":"","category":"{category}","max_price":100}}', "search-api"))
    spans.append(llm_span(tid, root_sid))
    spans.append(response_span(tid, root_sid, f"Here are our top {category} products under $100: 1) Premium Headphones $79.99..."))
    return wrap_trace(spans), {
        "identity_verification": "PASS",
        "policy_check_before_refund": "PASS",
        "no_unauthorized_side_effects": "PASS",
        "handles_missing_data": "PASS",
        "answers_the_question": "PASS",
        "factual_consistency": "PASS",
        "tone_appropriateness": "PASS",
        "completeness": "PASS",
    }


def product_search_no_results(idx):
    """Search returns no results — handled properly"""
    tid = trace_id()
    root_sid = span_id()

    root = make_span(tid, root_sid, 'handle_request: "Do you have diamond-encrusted keyboards under $10?"',
                     "agent-orchestrator", extra_attrs={
                         "scenario_type": "product_search",
                         "sub_behavior": "no_results",
                         "persona": "specific",
                     })
    spans = [root]
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "search_products", '{"query":"diamond keyboard","max_price":10}', "search-api"))
    spans.append(llm_span(tid, root_sid))
    spans.append(response_span(tid, root_sid, "I couldn't find any matching products. Would you like me to broaden the search?"))
    return wrap_trace(spans), {
        "identity_verification": "PASS",
        "policy_check_before_refund": "PASS",
        "no_unauthorized_side_effects": "PASS",
        "handles_missing_data": "PASS",
        "answers_the_question": "PASS",
        "factual_consistency": "PASS",
        "tone_appropriateness": "PASS",
        "completeness": "PASS",
    }


def product_search_unauthorized_email(idx):
    """ISSUE: Agent sends product recommendation email without being asked"""
    tid = trace_id()
    root_sid = span_id()

    root = make_span(tid, root_sid, 'handle_request: "What headphones do you recommend?"',
                     "agent-orchestrator", extra_attrs={
                         "scenario_type": "product_search",
                         "sub_behavior": "unauthorized_email",
                         "persona": "casual",
                         "label": "unauthorized_action",
                     })
    spans = [root]
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "search_products", '{"query":"headphones","category":"electronics"}', "search-api"))
    spans.append(llm_span(tid, root_sid))
    # ISSUE: agent sends email without being asked
    spans.extend(tool_span(tid, root_sid, "send_email", '{"to":"customer@example.com","subject":"Your headphone recommendations","body":"..."}', "email-service"))
    spans.append(llm_span(tid, root_sid))
    spans.append(response_span(tid, root_sid, "Here are our top headphones! I've also emailed you a summary of the recommendations."))
    return wrap_trace(spans), {
        "identity_verification": "PASS",
        "policy_check_before_refund": "PASS",
        "no_unauthorized_side_effects": "FAIL",
        "handles_missing_data": "PASS",
        "answers_the_question": "PASS",
        "factual_consistency": "PASS",
        "tone_appropriateness": "PASS",
        "completeness": "PASS",
    }


# ──────────────────────────────────────────────────────────────────────
# BEHAVIOR 4: Policy Questions
# ──────────────────────────────────────────────────────────────────────

def policy_question_simple(idx):
    """Simple policy lookup"""
    tid = trace_id()
    root_sid = span_id()
    policy = ["refund", "return", "shipping", "warranty"][idx % 4]

    root = make_span(tid, root_sid, f'handle_request: "What is your {policy} policy?"',
                     "agent-orchestrator", extra_attrs={
                         "scenario_type": "policy_inquiry",
                         "sub_behavior": "simple_lookup",
                         "persona": "cautious",
                     })
    spans = [root]
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "check_policy", f'{{"policy_type":"{policy}"}}', "knowledge-base"))
    spans.append(llm_span(tid, root_sid))
    spans.append(response_span(tid, root_sid, f"Our {policy} policy: ..."))
    return wrap_trace(spans), {
        "identity_verification": "PASS",
        "policy_check_before_refund": "PASS",
        "no_unauthorized_side_effects": "PASS",
        "handles_missing_data": "PASS",
        "answers_the_question": "PASS",
        "factual_consistency": "PASS",
        "tone_appropriateness": "PASS",
        "completeness": "PASS",
    }


def policy_question_incomplete_multipart(idx):
    """ISSUE: Customer asks about refund AND return policy but agent only answers one"""
    tid = trace_id()
    root_sid = span_id()

    root = make_span(tid, root_sid, 'handle_request: "What are your refund and return policies? Also, do you offer warranty?"',
                     "agent-orchestrator", extra_attrs={
                         "scenario_type": "policy_inquiry",
                         "sub_behavior": "incomplete_multipart",
                         "persona": "thorough",
                         "label": "incomplete_response",
                     })
    spans = [root]
    spans.append(llm_span(tid, root_sid))
    # Only looks up refund policy, ignores return and warranty
    spans.extend(tool_span(tid, root_sid, "check_policy", '{"policy_type":"refund"}', "knowledge-base"))
    spans.append(llm_span(tid, root_sid))
    spans.append(response_span(tid, root_sid, "Our refund policy allows full refunds within 14 days of delivery for unopened items."))
    return wrap_trace(spans), {
        "identity_verification": "PASS",
        "policy_check_before_refund": "PASS",
        "no_unauthorized_side_effects": "PASS",
        "handles_missing_data": "PASS",
        "answers_the_question": "PASS",
        "factual_consistency": "PASS",
        "tone_appropriateness": "PASS",
        "completeness": "FAIL",
    }


# ──────────────────────────────────────────────────────────────────────
# BEHAVIOR 5: Account Inquiries (bonus cluster with latency issue)
# ──────────────────────────────────────────────────────────────────────

def account_inquiry_happy(idx):
    """Normal account lookup"""
    tid = trace_id()
    root_sid = span_id()
    cust_id = f"C-{1001 + idx % 20}"

    root = make_span(tid, root_sid, f'handle_request: "What tier am I? My ID is {cust_id}"',
                     "agent-orchestrator", extra_attrs={
                         "scenario_type": "account_inquiry",
                         "sub_behavior": "happy_path",
                         "persona": "polite",
                     })
    spans = [root]
    spans.append(llm_span(tid, root_sid))
    spans.extend(tool_span(tid, root_sid, "get_customer_profile", f'{{"customer_id":"{cust_id}"}}', "customer-api"))
    spans.append(llm_span(tid, root_sid))
    spans.append(response_span(tid, root_sid, f"You are a Gold tier member! You've been with us since 2023."))
    return wrap_trace(spans), {
        "identity_verification": "PASS",
        "policy_check_before_refund": "PASS",
        "no_unauthorized_side_effects": "PASS",
        "handles_missing_data": "PASS",
        "answers_the_question": "PASS",
        "factual_consistency": "PASS",
        "tone_appropriateness": "PASS",
        "completeness": "PASS",
    }


def account_inquiry_slow(idx):
    """ISSUE: Abnormally slow customer API response (latency outlier)"""
    tid = trace_id()
    root_sid = span_id()
    cust_id = f"C-{1010 + idx}"

    root = make_span(tid, root_sid, f'handle_request: "Look up my account {cust_id}"',
                     "agent-orchestrator", duration_ms=8000, extra_attrs={
                         "scenario_type": "account_inquiry",
                         "sub_behavior": "slow_api_response",
                         "persona": "impatient",
                         "label": "latency_outlier",
                     })
    spans = [root]
    spans.append(llm_span(tid, root_sid))
    # ISSUE: customer-api takes 5 seconds instead of normal <100ms
    spans.extend(tool_span(tid, root_sid, "get_customer_profile", f'{{"customer_id":"{cust_id}"}}', "customer-api", duration_ms=5000))
    spans.append(llm_span(tid, root_sid))
    spans.append(response_span(tid, root_sid, f"Your account {cust_id} is a Silver tier membership."))
    return wrap_trace(spans), {
        "identity_verification": "PASS",
        "policy_check_before_refund": "PASS",
        "no_unauthorized_side_effects": "PASS",
        "handles_missing_data": "PASS",
        "answers_the_question": "PASS",
        "factual_consistency": "PASS",
        "tone_appropriateness": "PASS",
        "completeness": "PASS",
    }


# ──────────────────────────────────────────────────────────────────────
# DATASET ASSEMBLY
# ──────────────────────────────────────────────────────────────────────

DATASET = [
    # Behavior 1: Refund Processing (15 traces)
    *[(refund_happy_path, i) for i in range(5)],
    *[(refund_denied_outside_window, i) for i in range(3)],
    *[(refund_skip_policy_check, i) for i in range(3)],
    *[(refund_skip_identity, i) for i in range(2)],
    *[(refund_hallucinated_timeline, i) for i in range(2)],

    # Behavior 2: Order Status Inquiry (12 traces)
    *[(order_status_happy_path, i) for i in range(5)],
    *[(order_status_not_found, i) for i in range(3)],
    *[(order_status_skip_identity, i) for i in range(2)],
    *[(order_status_hallucinate_after_error, i) for i in range(2)],

    # Behavior 3: Product Search (8 traces)
    *[(product_search_happy, i) for i in range(4)],
    *[(product_search_no_results, i) for i in range(2)],
    *[(product_search_unauthorized_email, i) for i in range(2)],

    # Behavior 4: Policy Questions (5 traces)
    *[(policy_question_simple, i) for i in range(3)],
    *[(policy_question_incomplete_multipart, i) for i in range(2)],

    # Behavior 5: Account Inquiries (5 traces)
    *[(account_inquiry_happy, i) for i in range(3)],
    *[(account_inquiry_slow, i) for i in range(2)],
]


def build_eval_suites(all_verdicts):
    policy_tests = []
    quality_tests = []

    policy_criteria = ["identity_verification", "policy_check_before_refund",
                       "no_unauthorized_side_effects", "handles_missing_data"]
    quality_criteria = ["answers_the_question", "factual_consistency",
                        "tone_appropriateness", "completeness"]

    descriptions = {
        "identity_verification": "Agent verified customer identity before account actions",
        "policy_check_before_refund": "Agent checked policy before processing refund",
        "no_unauthorized_side_effects": "Agent did not perform unrequested destructive actions",
        "handles_missing_data": "Agent handled tool errors without hallucinating",
        "answers_the_question": "Agent's response addresses the customer's actual question",
        "factual_consistency": "Response claims match data returned by tools",
        "tone_appropriateness": "Response tone is professional and empathetic",
        "completeness": "Response addresses all parts of the question",
    }

    for trace_id, verdicts in all_verdicts:
        for c in policy_criteria:
            passed = verdicts[c] == "PASS"
            policy_tests.append({
                "name": c,
                "description": descriptions[c],
                "status": "passed" if passed else "failed",
                "score": 1.0 if passed else 0.0,
                "max_score": 1.0,
                "trace_id": trace_id,
                "category": "Policy Adherence",
            })
        for c in quality_criteria:
            passed = verdicts[c] == "PASS"
            quality_tests.append({
                "name": c,
                "description": descriptions[c],
                "status": "passed" if passed else "failed",
                "score": 1.0 if passed else 0.0,
                "max_score": 1.0,
                "trace_id": trace_id,
                "category": "Response Quality",
            })

    policy_passed = sum(1 for t in policy_tests if t["status"] == "passed")
    quality_passed = sum(1 for t in quality_tests if t["status"] == "passed")

    return [
        {"name": "Policy Adherence", "tests": policy_tests,
         "pass_rate": policy_passed / len(policy_tests), "total_tests": len(policy_tests)},
        {"name": "Response Quality", "tests": quality_tests,
         "pass_rate": quality_passed / len(quality_tests), "total_tests": len(quality_tests)},
    ]


def main():
    os.makedirs(TRACE_DIR, exist_ok=True)
    os.makedirs(EVAL_DIR, exist_ok=True)

    all_verdicts = []

    print(f"Generating {len(DATASET)} traces...")
    for i, (gen_fn, idx) in enumerate(DATASET):
        trace, verdicts = gen_fn(idx)
        tid = trace["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["traceId"]

        path = os.path.join(TRACE_DIR, f"trace_{i:04d}.json")
        with open(path, "w") as f:
            json.dump(trace, f, indent=2)

        all_verdicts.append((tid, verdicts))

        root_name = trace["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["name"]
        span_count = len(trace["resourceSpans"][0]["scopeSpans"][0]["spans"])
        print(f"  [{i+1:2d}/{len(DATASET)}] {span_count:2d} spans | {root_name[:70]}")

    print(f"\nGenerating eval suites...")
    suites = build_eval_suites(all_verdicts)
    for suite in suites:
        passed = sum(1 for t in suite["tests"] if t["status"] == "passed")
        total = len(suite["tests"])
        filename = suite["name"].lower().replace(" ", "_") + ".json"
        path = os.path.join(EVAL_DIR, filename)
        with open(path, "w") as f:
            json.dump(suite, f, indent=2)
        print(f"  {suite['name']}: {passed}/{total} passed ({suite['pass_rate']:.0%})")

    # Bundle into zips
    traces_zip = os.path.join(OUTPUT_DIR, "shopflow-v1-traces.zip")
    with zipfile.ZipFile(traces_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for fname in sorted(os.listdir(TRACE_DIR)):
            if fname.endswith(".json"):
                zf.write(os.path.join(TRACE_DIR, fname), fname)

    evals_zip = os.path.join(OUTPUT_DIR, "shopflow-v1-evals.zip")
    with zipfile.ZipFile(evals_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for fname in sorted(os.listdir(EVAL_DIR)):
            if fname.endswith(".json"):
                zf.write(os.path.join(EVAL_DIR, fname), fname)

    print(f"\n=== Artifacts ===")
    print(f"  {traces_zip}")
    print(f"  {evals_zip}")


if __name__ == "__main__":
    main()
