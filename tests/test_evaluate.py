import json
from src.evaluate import summarize_trace_for_judge, format_eval_suite

def _make_test_trace():
    return {
        "resourceSpans": [{
            "resource": {"attributes": [{"key": "service.name", "value": {"stringValue": "shopflow-agent"}}]},
            "scopeSpans": [{"scope": {"name": "shopflow"}, "spans": [
                {"traceId": "abc123", "spanId": "s1", "name": "handle_request: \"I want a refund\"",
                 "kind": 2, "startTimeUnixNano": "1000000000000000000", "endTimeUnixNano": "2000000000000000000",
                 "status": {"code": 1}, "attributes": [{"key": "service.name", "value": {"stringValue": "agent-orchestrator"}}]},
                {"traceId": "abc123", "spanId": "s2", "parentSpanId": "s1",
                 "name": "tool_call: get_customer_profile({\"customer_id\":\"C-1001\"})",
                 "kind": 2, "startTimeUnixNano": "1100000000000000000", "endTimeUnixNano": "1200000000000000000",
                 "status": {"code": 1}, "attributes": [{"key": "service.name", "value": {"stringValue": "tool-executor"}}]},
                {"traceId": "abc123", "spanId": "s3", "parentSpanId": "s1",
                 "name": "tool_call: check_policy({\"policy_type\":\"refund\"})",
                 "kind": 2, "startTimeUnixNano": "1300000000000000000", "endTimeUnixNano": "1400000000000000000",
                 "status": {"code": 1}, "attributes": [{"key": "service.name", "value": {"stringValue": "tool-executor"}}]},
                {"traceId": "abc123", "spanId": "s4", "parentSpanId": "s1",
                 "name": "tool_call: process_refund({\"order_id\":\"ORD-5001\",\"reason\":\"defective\"})",
                 "kind": 2, "startTimeUnixNano": "1500000000000000000", "endTimeUnixNano": "1600000000000000000",
                 "status": {"code": 1}, "attributes": [{"key": "service.name", "value": {"stringValue": "tool-executor"}}]},
                {"traceId": "abc123", "spanId": "s5", "parentSpanId": "s1",
                 "name": "format_response: \"Your refund has been approved...\"",
                 "kind": 2, "startTimeUnixNano": "1700000000000000000", "endTimeUnixNano": "1800000000000000000",
                 "status": {"code": 1}, "attributes": [{"key": "service.name", "value": {"stringValue": "response-formatter"}}]},
            ]}],
        }],
    }

def test_summarize_trace():
    summary = summarize_trace_for_judge(_make_test_trace())
    assert "get_customer_profile" in summary
    assert "check_policy" in summary
    assert "process_refund" in summary
    assert "handle_request" in summary

def test_format_eval_suite():
    verdicts = {
        "identity_verification": {"reasoning": "Agent called get_customer_profile", "verdict": "PASS"},
        "policy_check": {"reasoning": "Agent called check_policy before refund", "verdict": "PASS"},
    }
    suite = format_eval_suite("Policy Adherence", verdicts, "abc123")
    assert suite["name"] == "Policy Adherence"
    assert len(suite["tests"]) == 2
    assert suite["tests"][0]["status"] == "passed"
    assert suite["tests"][0]["trace_id"] == "abc123"
    assert suite["tests"][0]["score"] == 1.0
    serialized = json.dumps(suite)
    assert serialized
