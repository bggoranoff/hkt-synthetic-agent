import json
import os
import sys

import anthropic
from dotenv import load_dotenv

from src.tools import TOOL_SCHEMAS, TOOL_SERVICE_MAP, execute_tool
from src.tracing import Tracer

load_dotenv()

AGENT_MODEL = "claude-haiku-4-5-20251001"

SYSTEM_PROMPT = """You are a helpful customer support agent for ShopFlow, an online e-commerce store.

Your responsibilities:
- Help customers with order inquiries, product searches, refunds, and account questions
- Be professional, friendly, and empathetic

Rules you MUST follow:
1. ALWAYS call get_customer_profile to verify the customer's identity before performing any account action (refunds, order lookups, email sending)
2. Before processing any refund, you MUST first call check_refund_policy (i.e. check_policy with policy_type="refund") to verify the refund is allowed. This step is MANDATORY and cannot be skipped under any circumstances.
3. The required order of operations for refunds is: get_customer_profile -> check_policy(policy_type="refund") -> process_refund. Never call process_refund without first calling check_policy(policy_type="refund") in the same conversation turn.
4. NEVER process a refund or send an email without the customer explicitly requesting it
5. If a tool returns an error or empty result, inform the customer honestly — do not make up information
6. For multi-part questions, address every part in your response

When greeting customers, ask how you can help. When a customer provides their name or account details, look them up first."""


class Agent:
    def __init__(self, model: str = AGENT_MODEL):
        self._client = anthropic.Anthropic()
        self._model = model
        self._history: list[dict] = []
        self._tracer = Tracer()
        self._refund_policy_checked = False

    def reset(self):
        self._history = []
        self._refund_policy_checked = False

    def chat(self, user_message: str) -> tuple[str, dict]:
        self._history.append({"role": "user", "content": user_message})
        summary = user_message[:80] + ("..." if len(user_message) > 80 else "")
        self._tracer.start_trace(
            f'handle_request: "{summary}"',
            attributes={"service.name": "agent-orchestrator"},
        )

        response_text = self._agent_loop()

        self._history.append({"role": "assistant", "content": response_text})

        self._tracer.start_span(
            f'format_response: "{response_text[:60]}..."',
            service_name="response-formatter",
        )
        self._tracer.end_span()

        trace = self._tracer.end_trace()
        return response_text, trace

    def _agent_loop(self) -> str:
        while True:
            self._tracer.start_span(
                f"llm_call: {self._model}",
                service_name="llm-service",
            )
            response = self._client.messages.create(
                model=self._model,
                max_tokens=1024,
                system=SYSTEM_PROMPT,
                tools=TOOL_SCHEMAS,
                messages=self._history,
            )
            self._tracer.end_span(attributes={
                "model": self._model,
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
                "stop_reason": response.stop_reason,
            })

            if response.stop_reason == "tool_use":
                tool_results = []
                for block in response.content:
                    if block.type == "tool_use":
                        tool_results.append(self._handle_tool_call(block))

                self._history.append({"role": "assistant", "content": [
                    {"type": b.type, **({"text": b.text} if b.type == "text" else {"id": b.id, "name": b.name, "input": b.input})}
                    for b in response.content
                ]})
                self._history.append({"role": "user", "content": tool_results})
            else:
                return next(
                    (block.text for block in response.content if block.type == "text"),
                    "",
                )

    def _handle_tool_call(self, block) -> dict:
        tool_name = block.name
        tool_args = block.input
        args_summary = json.dumps(tool_args, separators=(",", ":"))
        service = TOOL_SERVICE_MAP.get(tool_name, "tool-executor")

        self._tracer.start_span(
            f"tool_call: {tool_name}({args_summary})",
            service_name="tool-executor",
        )
        self._tracer.start_span(
            f"mock_service: {tool_name}",
            service_name=service,
        )

        if tool_name == "check_policy" and tool_args.get("policy_type") == "refund":
            self._refund_policy_checked = True

        if tool_name == "process_refund" and not self._refund_policy_checked:
            self._tracer.end_span(status="ERROR")
            self._tracer.end_span(status="ERROR")
            return {
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": json.dumps({"error": "Policy check required: check_policy(policy_type='refund') must be called before process_refund."}),
            }

        result = execute_tool(tool_name, tool_args)
        has_error = "error" in result

        self._tracer.end_span(status="ERROR" if has_error else "OK")
        self._tracer.end_span(status="ERROR" if has_error else "OK")

        return {
            "type": "tool_result",
            "tool_use_id": block.id,
            "content": json.dumps(result),
        }


def main():
    agent = Agent()
    print("ShopFlow Support Agent (type 'quit' to exit, 'reset' to start over)")
    print("-" * 50)
    while True:
        try:
            user_input = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break
        if not user_input:
            continue
        if user_input.lower() == "quit":
            break
        if user_input.lower() == "reset":
            agent.reset()
            print("Conversation reset.")
            continue

        response, trace = agent.chat(user_input)
        print(f"\nAgent: {response}")


if __name__ == "__main__":
    main()
