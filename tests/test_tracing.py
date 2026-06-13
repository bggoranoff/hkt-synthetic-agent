import json
from src.tracing import Tracer

def test_tracer_creates_root_span():
    tracer = Tracer(service_name="test-service")
    tracer.start_trace("test-request")
    trace = tracer.end_trace()
    assert trace["resourceSpans"][0]["resource"]["attributes"][0]["value"]["stringValue"] == "test-service"
    spans = trace["resourceSpans"][0]["scopeSpans"][0]["spans"]
    assert len(spans) == 1
    root = spans[0]
    assert root["name"] == "test-request"
    assert "parentSpanId" not in root or root["parentSpanId"] is None
    assert root["status"]["code"] == 1

def test_tracer_creates_child_spans():
    tracer = Tracer(service_name="test-service")
    tracer.start_trace("root-op")
    tracer.start_span("child-op", service_name="child-service")
    tracer.end_span()
    trace = tracer.end_trace()
    spans = trace["resourceSpans"][0]["scopeSpans"][0]["spans"]
    assert len(spans) == 2
    root = next(s for s in spans if s["name"] == "root-op")
    child = next(s for s in spans if s["name"] == "child-op")
    assert child["parentSpanId"] == root["spanId"]

def test_tracer_sets_error_status():
    tracer = Tracer(service_name="test-service")
    tracer.start_trace("root-op")
    tracer.start_span("failing-op", service_name="svc")
    tracer.end_span(status="ERROR")
    trace = tracer.end_trace(status="ERROR")
    spans = trace["resourceSpans"][0]["scopeSpans"][0]["spans"]
    failing = next(s for s in spans if s["name"] == "failing-op")
    assert failing["status"]["code"] == 2

def test_tracer_attributes():
    tracer = Tracer(service_name="test-service")
    tracer.start_trace("root", attributes={"model": "haiku", "tokens": 150})
    trace = tracer.end_trace()
    spans = trace["resourceSpans"][0]["scopeSpans"][0]["spans"]
    attrs = {a["key"]: a["value"] for a in spans[0]["attributes"]}
    assert attrs["model"]["stringValue"] == "haiku"
    assert attrs["tokens"]["intValue"] == 150

def test_trace_timestamps_are_nanoseconds():
    tracer = Tracer(service_name="test-service")
    tracer.start_trace("root")
    trace = tracer.end_trace()
    spans = trace["resourceSpans"][0]["scopeSpans"][0]["spans"]
    start = int(spans[0]["startTimeUnixNano"])
    end = int(spans[0]["endTimeUnixNano"])
    assert start > 1_000_000_000_000_000_000
    assert end >= start

def test_trace_json_serializable():
    tracer = Tracer(service_name="test-service")
    tracer.start_trace("root")
    tracer.start_span("child", service_name="svc", attributes={"key": "value"})
    tracer.end_span()
    trace = tracer.end_trace()
    serialized = json.dumps(trace)
    parsed = json.loads(serialized)
    assert parsed["resourceSpans"][0]["scopeSpans"][0]["spans"]
