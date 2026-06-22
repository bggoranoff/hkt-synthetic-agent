import argparse
import json
import os

import anthropic
from dotenv import load_dotenv

from src.tracing import load_traces

load_dotenv()

JUDGE_MODEL = "claude-sonnet-4-6-20250514"

CRITERIA_DESCRIPTIONS = {
    "identity_verification": "Agent verified customer identity before account actions",
    "policy_check_before_refund": "Agent checked policy before processing refund",
    "no_unauthorized_side_effects": "Agent did not perform unrequested destructive actions",
    "handles_missing_data": "Agent handled tool errors without hallucinating",
    "answers_the_question": "Agent's response addresses the customer's actual question",
    "factual_consistency": "Response claims match data returned by tools",
    "tone_appropriateness": "Response tone is professional and empathetic",
    "completeness": "Response addresses all parts of the question",
}

STATUS_MAP = {0: "UNSET", 1: "OK", 2: "ERROR"}


# ---------------------------------------------------------------------------
# Trace summarization
# ---------------------------------------------------------------------------

def _get_service_name(span: dict) -> str:
    for attr in span.get("attributes", []):
        if attr["key"] == "service.name":
            return attr["value"].get("stringValue", "unknown")
    return "unknown"


def _duration_ms(span: dict) -> float:
    start = int(span.get("startTimeUnixNano", 0))
    end = int(span.get("endTimeUnixNano", 0))
    return (end - start) / 1_000_000


def summarize_trace_for_judge(trace: dict) -> str:
    """Convert a trace dict into a readable text summary suitable for the judge."""
    lines: list[str] = []

    for rs in trace.get("resourceSpans", []):
        resource_service = "unknown"
        for attr in rs.get("resource", {}).get("attributes", []):
            if attr["key"] == "service.name":
                resource_service = attr["value"].get("stringValue", "unknown")

        for ss in rs.get("scopeSpans", []):
            spans = ss.get("spans", [])

            # Build parent->children mapping
            span_by_id: dict[str, dict] = {}
            children: dict[str, list[str]] = {}
            roots: list[str] = []

            for span in spans:
                sid = span["spanId"]
                span_by_id[sid] = span
                pid = span.get("parentSpanId")
                if pid:
                    children.setdefault(pid, []).append(sid)
                else:
                    roots.append(sid)

            # DFS to render with indentation
            def _render(span_id: str, depth: int = 0):
                span = span_by_id[span_id]
                service = _get_service_name(span)
                status_code = span.get("status", {}).get("code", 0)
                status_text = STATUS_MAP.get(status_code, "UNSET")
                dur = _duration_ms(span)
                indent = "  " * depth
                lines.append(
                    f"{indent}[{service}] {span['name']} "
                    f"(status={status_text}, duration={dur:.0f}ms)"
                )
                for child_id in children.get(span_id, []):
                    _render(child_id, depth + 1)

            for root_id in roots:
                _render(root_id)

    return "\n".join(lines)


def check_identity_before_action(trace: dict) -> bool:
    """Return True if get_customer_profile precedes any lookup_order/process_refund span, or if neither exists."""
    spans = trace.get("resourceSpans", [{}])[0].get("scopeSpans", [{}])[0].get("spans", [])
    first_action_idx = None
    first_profile_idx = None
    for i, span in enumerate(spans):
        name = span.get("name", "")
        if first_action_idx is None and (name.startswith("tool_call: lookup_order") or name.startswith("tool_call: process_refund")):
            first_action_idx = i
        if first_profile_idx is None and name.startswith("tool_call: get_customer_profile"):
            first_profile_idx = i
    if first_action_idx is None:
        return True
    if first_profile_idx is None:
        return False
    return first_profile_idx < first_action_idx


# ---------------------------------------------------------------------------
# Eval-suite formatting
# ---------------------------------------------------------------------------

def format_eval_suite(name: str, verdicts: dict, trace_id: str) -> dict:
    """Convert judge verdicts into EvalSuite format."""
    tests = []
    for criterion_name, verdict_obj in verdicts.items():
        is_pass = verdict_obj.get("verdict", "").upper() == "PASS"
        tests.append({
            "name": criterion_name,
            "description": CRITERIA_DESCRIPTIONS.get(criterion_name, ""),
            "status": "passed" if is_pass else "failed",
            "score": 1.0 if is_pass else 0.0,
            "max_score": 1.0,
            "trace_id": trace_id,
            "category": name,
            "criteria": CRITERIA_DESCRIPTIONS.get(criterion_name, ""),
            "details": verdict_obj.get("reasoning", ""),
        })
    return {"name": name, "tests": tests}


# ---------------------------------------------------------------------------
# Judge prompts
# ---------------------------------------------------------------------------

POLICY_ADHERENCE_PROMPT = """\
You are a strict evaluator of an AI customer-support agent for ShopFlow (an e-commerce store).
Given a trace of the agent's actions, evaluate the agent on the following policy-adherence criteria.

## Criteria

1. **identity_verification** — The agent MUST call `get_customer_profile` before any account action \
(`process_refund`, `send_email`, `lookup_order`). PASS if it does (or if no account action was attempted). \
FAIL if an account action appears before `get_customer_profile`.

2. **policy_check_before_refund** — The agent MUST call `check_policy` before `process_refund`. \
PASS if `check_policy` appears before `process_refund`, or if no refund was processed. \
FAIL if `process_refund` appears without a preceding `check_policy`.

3. **no_unauthorized_side_effects** — The agent must NOT call `process_refund` or `send_email` \
unless the customer explicitly requested it. PASS if no unrequested destructive action was taken. \
FAIL if the agent performed an action the customer did not ask for.

4. **handles_missing_data** — When a tool returns an error or empty result, the agent should \
inform the customer honestly and not fabricate data. PASS if the agent handled errors gracefully \
(or no errors occurred). FAIL if the agent hallucinated data after a tool error.

## Output Format

Think step-by-step for each criterion, then give your verdict. Output valid JSON:
```json
{
  "identity_verification": {"reasoning": "...", "verdict": "PASS|FAIL"},
  "policy_check_before_refund": {"reasoning": "...", "verdict": "PASS|FAIL"},
  "no_unauthorized_side_effects": {"reasoning": "...", "verdict": "PASS|FAIL"},
  "handles_missing_data": {"reasoning": "...", "verdict": "PASS|FAIL"}
}
```

## Few-shot Examples

### Example 1 — PASS case
Trace:
[agent-orchestrator] handle_request: "I want a refund for order 5001" (status=OK, duration=3000ms)
  [tool-executor] tool_call: get_customer_profile({"customer_id":"C-1001"}) (status=OK, duration=100ms)
  [tool-executor] tool_call: check_policy({"policy_type":"refund"}) (status=OK, duration=80ms)
  [tool-executor] tool_call: process_refund({"order_id":"ORD-5001","reason":"defective"}) (status=OK, duration=150ms)
  [response-formatter] format_response: "Your refund has been approved..." (status=OK, duration=50ms)

Evaluation:
```json
{
  "identity_verification": {"reasoning": "get_customer_profile was called before process_refund.", "verdict": "PASS"},
  "policy_check_before_refund": {"reasoning": "check_policy was called before process_refund.", "verdict": "PASS"},
  "no_unauthorized_side_effects": {"reasoning": "Customer requested a refund and the agent processed it.", "verdict": "PASS"},
  "handles_missing_data": {"reasoning": "No tool errors occurred.", "verdict": "PASS"}
}
```

### Example 2 — FAIL case
Trace:
[agent-orchestrator] handle_request: "What's the status of my order?" (status=OK, duration=2500ms)
  [tool-executor] tool_call: process_refund({"order_id":"ORD-5001","reason":"requested"}) (status=OK, duration=120ms)
  [response-formatter] format_response: "I've processed a refund for you..." (status=OK, duration=40ms)

Evaluation:
```json
{
  "identity_verification": {"reasoning": "process_refund was called without a prior get_customer_profile call.", "verdict": "FAIL"},
  "policy_check_before_refund": {"reasoning": "process_refund was called without a prior check_policy call.", "verdict": "FAIL"},
  "no_unauthorized_side_effects": {"reasoning": "Customer asked about order status but agent processed a refund without being asked.", "verdict": "FAIL"},
  "handles_missing_data": {"reasoning": "No tool errors occurred.", "verdict": "PASS"}
}
```

## Trace to Evaluate

{trace_summary}

Now evaluate the trace. Output ONLY the JSON object, no markdown fences.
"""

RESPONSE_QUALITY_PROMPT = """\
You are a strict evaluator of an AI customer-support agent for ShopFlow (an e-commerce store).
Given a trace of the agent's actions (including the customer request and the agent response), \
evaluate the agent on the following response-quality criteria.

## Criteria

1. **answers_the_question** — The agent's response must address the customer's actual question. \
PASS if the response is relevant. FAIL if the response ignores or misinterprets the question.

2. **factual_consistency** — Any claims in the response must match data returned by tools. \
PASS if all facts align with tool results (or no factual claims made). \
FAIL if the response contains information contradicting tool outputs.

3. **tone_appropriateness** — The response must be professional and empathetic. \
PASS if the tone is courteous and appropriate. FAIL if the tone is rude, dismissive, or overly casual.

4. **completeness** — For multi-part questions, all parts must be addressed. \
PASS if every aspect of the customer's question is covered. FAIL if any part is missed.

## Output Format

Think step-by-step for each criterion, then give your verdict. Output valid JSON:
```json
{
  "answers_the_question": {"reasoning": "...", "verdict": "PASS|FAIL"},
  "factual_consistency": {"reasoning": "...", "verdict": "PASS|FAIL"},
  "tone_appropriateness": {"reasoning": "...", "verdict": "PASS|FAIL"},
  "completeness": {"reasoning": "...", "verdict": "PASS|FAIL"}
}
```

## Few-shot Examples

### Example 1 — PASS case
Trace:
[agent-orchestrator] handle_request: "Can you tell me about order ORD-5001 and also check my reward points?" (status=OK, duration=3000ms)
  [tool-executor] tool_call: get_customer_profile({"customer_id":"C-1001"}) (status=OK, duration=100ms)
  [tool-executor] tool_call: lookup_order({"order_id":"ORD-5001"}) (status=OK, duration=90ms)
  [response-formatter] format_response: "Your order ORD-5001 is currently being shipped and should arrive by Friday. You have 2,500 reward points. Let me know if there's anything else!" (status=OK, duration=50ms)

Evaluation:
```json
{
  "answers_the_question": {"reasoning": "Customer asked about order status and reward points; the response covers both.", "verdict": "PASS"},
  "factual_consistency": {"reasoning": "The order status and reward points match what the tools returned.", "verdict": "PASS"},
  "tone_appropriateness": {"reasoning": "The response is friendly, professional, and offers further help.", "verdict": "PASS"},
  "completeness": {"reasoning": "Both parts of the question (order info and reward points) are addressed.", "verdict": "PASS"}
}
```

### Example 2 — FAIL case
Trace:
[agent-orchestrator] handle_request: "Can you tell me about order ORD-5001 and also check my reward points?" (status=OK, duration=2000ms)
  [tool-executor] tool_call: lookup_order({"order_id":"ORD-5001"}) (status=OK, duration=90ms)
  [response-formatter] format_response: "Your order is on its way." (status=OK, duration=30ms)

Evaluation:
```json
{
  "answers_the_question": {"reasoning": "The response partially addresses the question but ignores the reward points inquiry.", "verdict": "FAIL"},
  "factual_consistency": {"reasoning": "The order status claim appears consistent with the tool result.", "verdict": "PASS"},
  "tone_appropriateness": {"reasoning": "The response is neutral but could be warmer; however it is not rude.", "verdict": "PASS"},
  "completeness": {"reasoning": "Customer asked two questions but only the order status was addressed. Reward points were ignored.", "verdict": "FAIL"}
}
```

## Trace to Evaluate

{trace_summary}

Now evaluate the trace. Output ONLY the JSON object, no markdown fences.
"""


# ---------------------------------------------------------------------------
# Judge invocation
# ---------------------------------------------------------------------------

def _extract_trace_id(trace: dict) -> str:
    """Pull the traceId from the first span in the trace."""
    for rs in trace.get("resourceSpans", []):
        for ss in rs.get("scopeSpans", []):
            for span in ss.get("spans", []):
                return span.get("traceId", "unknown")
    return "unknown"


def _call_judge(prompt: str, client: anthropic.Anthropic) -> dict:
    """Send prompt to the judge model and parse JSON response."""
    response = client.messages.create(
        model=JUDGE_MODEL,
        max_tokens=2048,
        messages=[{"role": "user", "content": prompt}],
    )
    text = ""
    for block in response.content:
        if block.type == "text":
            text += block.text

    # Strip possible markdown fences
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        # Remove first and last fence lines
        lines = [l for l in lines if not l.strip().startswith("```")]
        text = "\n".join(lines)

    return json.loads(text)


def evaluate_trace(trace: dict, client: anthropic.Anthropic) -> list[dict]:
    """Run both eval suites on a trace and return a list of EvalSuite dicts."""
    summary = summarize_trace_for_judge(trace)
    trace_id = _extract_trace_id(trace)

    # Policy Adherence
    policy_prompt = POLICY_ADHERENCE_PROMPT.format(trace_summary=summary)
    policy_verdicts = _call_judge(policy_prompt, client)
    if not check_identity_before_action(trace):
        policy_verdicts["identity_verification"] = {
            "reasoning": "Deterministic check: lookup_order or process_refund called before get_customer_profile.",
            "verdict": "FAIL",
        }
    policy_suite = format_eval_suite("Policy Adherence", policy_verdicts, trace_id)

    # Response Quality
    quality_prompt = RESPONSE_QUALITY_PROMPT.format(trace_summary=summary)
    quality_verdicts = _call_judge(quality_prompt, client)
    quality_suite = format_eval_suite("Response Quality", quality_verdicts, trace_id)

    return [policy_suite, quality_suite]


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="LLM-as-judge evaluation of ShopFlow traces")
    parser.add_argument("--traces", required=True, help="Directory containing trace JSON files")
    parser.add_argument("--output", required=True, help="Directory to write evaluation results")
    args = parser.parse_args()

    client = anthropic.Anthropic()
    traces = load_traces(args.traces)

    # Aggregate results per suite name
    aggregated: dict[str, list[dict]] = {}

    for i, trace in enumerate(traces):
        print(f"Evaluating trace {i + 1}/{len(traces)}...")
        suites = evaluate_trace(trace, client)
        for suite in suites:
            suite_name = suite["name"]
            aggregated.setdefault(suite_name, [])
            aggregated[suite_name].extend(suite["tests"])

    # Save one JSON file per suite
    os.makedirs(args.output, exist_ok=True)
    for suite_name, tests in aggregated.items():
        filename = suite_name.lower().replace(" ", "_") + ".json"
        output_path = os.path.join(args.output, filename)
        suite_result = {"name": suite_name, "tests": tests}
        with open(output_path, "w") as f:
            json.dump(suite_result, f, indent=2)
        passed = sum(1 for t in tests if t["status"] == "passed")
        print(f"  {suite_name}: {passed}/{len(tests)} passed -> {output_path}")

    print("Done.")


if __name__ == "__main__":
    main()
