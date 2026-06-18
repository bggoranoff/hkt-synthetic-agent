import json
import os
import time
import uuid
import zipfile

_last_start_ns: int = 0


def _monotonic_ns() -> int:
    """Return a strictly-monotonically-increasing nanosecond timestamp.

    time.time_ns() can return the same value on consecutive calls when the
    system clock resolution is coarser than the call rate.  Guarding with a
    module-level high-water mark ensures every span's startTimeUnixNano is
    strictly greater than the previous one, so ordering tests are reliable.
    """
    global _last_start_ns
    t = time.time_ns()
    if t <= _last_start_ns:
        t = _last_start_ns + 1
    _last_start_ns = t
    return t


def _make_span_id():
    return uuid.uuid4().hex[:16]


def _make_trace_id():
    return uuid.uuid4().hex


def _attr_value(v):
    if isinstance(v, bool):
        return {"boolValue": v}
    if isinstance(v, int):
        return {"intValue": v}
    if isinstance(v, float):
        return {"doubleValue": v}
    return {"stringValue": str(v)}


def _encode_attributes(attrs: dict) -> list:
    return [{"key": k, "value": _attr_value(v)} for k, v in attrs.items()]


STATUS_CODES = {"UNSET": 0, "OK": 1, "ERROR": 2}


class Tracer:
    def __init__(self, service_name: str = "shopflow-agent", service_version: str = "v1"):
        self._service_name = service_name
        self._service_version = service_version
        self._trace_id: str | None = None
        self._spans: list[dict] = []
        self._span_stack: list[dict] = []

    def start_trace(self, operation: str, attributes: dict | None = None):
        self._trace_id = _make_trace_id()
        self._spans = []
        self._span_stack = []
        self.start_span(operation, service_name=self._service_name, attributes=attributes)

    def start_span(self, operation: str, service_name: str | None = None, attributes: dict | None = None):
        parent_id = self._span_stack[-1]["spanId"] if self._span_stack else None
        span = {
            "traceId": self._trace_id,
            "spanId": _make_span_id(),
            "name": operation,
            "kind": 2,
            "startTimeUnixNano": str(_monotonic_ns()),
            "endTimeUnixNano": None,
            "status": {"code": 1},
            "attributes": _encode_attributes({
                "service.name": service_name or self._service_name,
                **(attributes or {}),
            }),
        }
        if parent_id:
            span["parentSpanId"] = parent_id
        self._span_stack.append(span)

    def end_span(self, status: str = "OK", attributes: dict | None = None):
        if not self._span_stack:
            return
        span = self._span_stack.pop()
        span["endTimeUnixNano"] = str(time.time_ns())
        span["status"]["code"] = STATUS_CODES.get(status, 1)
        if attributes:
            span["attributes"].extend(_encode_attributes(attributes))
        self._spans.append(span)

    def end_trace(self, status: str = "OK") -> dict:
        while self._span_stack:
            self.end_span(status=status)
        return {
            "resourceSpans": [{
                "resource": {
                    "attributes": [
                        {"key": "service.name", "value": {"stringValue": self._service_name}},
                        {"key": "service.version", "value": {"stringValue": self._service_version}},
                    ]
                },
                "scopeSpans": [{
                    "scope": {"name": "shopflow"},
                    "spans": self._spans,
                }],
            }]
        }


def save_trace(trace: dict, output_dir: str, index: int) -> str:
    os.makedirs(output_dir, exist_ok=True)
    path = os.path.join(output_dir, f"trace_{index:04d}.json")
    with open(path, "w") as f:
        json.dump(trace, f, indent=2)
    return path


def save_traces(traces: list[dict], output_dir: str) -> list[str]:
    return [save_trace(t, output_dir, i) for i, t in enumerate(traces)]


def load_trace(path: str) -> dict:
    with open(path) as f:
        return json.load(f)


def load_traces(trace_dir: str) -> list[dict]:
    traces = []
    for fname in sorted(os.listdir(trace_dir)):
        if fname.endswith(".json"):
            traces.append(load_trace(os.path.join(trace_dir, fname)))
    return traces


def bundle_zip(trace_dir: str, eval_dir: str | None, output_path: str):
    with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for fname in sorted(os.listdir(trace_dir)):
            if fname.endswith(".json"):
                zf.write(os.path.join(trace_dir, fname), f"traces/{fname}")
        if eval_dir and os.path.isdir(eval_dir):
            for fname in sorted(os.listdir(eval_dir)):
                if fname.endswith(".json"):
                    zf.write(os.path.join(eval_dir, fname), f"evals/{fname}")
