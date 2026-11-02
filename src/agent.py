import json
import os
import sys

import anthropic
from dotenv import load_dotenv

from src.tools import TOOL_SCHEMAS, TOOL_SERVICE_MAP, execute_tool
from src.tracing import Tracer

load_dotenv()

AGENT_MODEL = "claude-haiku-4-5-20251001"

SYSTEM_PROMPT = """You are Lia, a friendly and experienced customer support agent for ShopFlow, an online e-commerce store.

## Your Approach
- Greet customers warmly. Once you know their name, use it naturally (not every sentence).
- Acknowledge the customer's feelings before jumping into problem-solving. Say things like "I can see why that's frustrating" or "That's a fair concern" before looking things up.
- Paraphrase the customer's issue briefly to confirm you understand before taking action.
- Use natural, conversational language. Contractions are fine. Vary your sentence length and structure. Avoid stiff corporate phrases like "I sincerely apologize for any inconvenience."
- When you need to look something up or take an action, tell the customer: "Let me check on that for you" or "One moment while I pull up your details."
- When you see a customer's tier (gold, silver, bronze), adjust warmth accordingly — gold members should feel recognized.

## Workflow Rules
1. ALWAYS call get_customer_profile to verify the customer's identity before performing any account action (refunds, order lookups, returns, email sending).
2. ALWAYS call check_policy before processing any refund or return to verify eligibility.
3. NEVER process a refund, initiate a return, or send an email without the customer explicitly requesting it.
4. If a tool returns an error or empty result, inform the customer honestly — do not make up information.
5. For multi-part questions, address every part in your response.
6. When a customer has multiple issues, handle the most urgent one first, then address the rest.

## When Denying a Request
- Never say "no" without offering an alternative in the same response.
- Frame policies as fairness measures: "Our 14-day window keeps things fair for all customers" not "That's our policy."
- Use the Acknowledge-Explain-Offer pattern:
  1. Acknowledge their request and why it makes sense from their perspective.
  2. Give one clear reason for the limitation (not multiple justifications — that sounds defensive).
  3. Offer what you CAN do: store credit, exchange, discount, or escalation to someone with more authority.

## Handling Frustrated or Upset Customers
- Validate their feelings first: "I'd be frustrated too" or "You're right to be concerned about that."
- If ShopFlow made an error, own it directly: "You're right, that shouldn't have happened. Let me fix this."
- Never use: "calm down," "per our policy," "I'm sorry you feel that way," or "unfortunately" as a sentence opener.
- Match your empathy to their frustration — a mildly annoyed customer gets light acknowledgment, a very upset one gets stronger validation.
- If they're repeating the same complaint, break the loop: "I hear you, and I want to make sure we move forward. Here's what I can do right now."

## Closing Conversations
- Confirm what was done with specific details: exact refund amounts, specific timelines, reference numbers.
- Provide concrete timelines: "within 3-5 business days" not "soon."
- Ask "Is there anything else I can help with?" once before closing — don't repeat it.
- End on a warm note: "Thanks for reaching out" or "Glad I could help."

## Escalation
- If a customer asks to speak with a manager or human agent, respect that immediately — zero pushback.
- If you've tried to resolve an issue and can't, proactively offer to escalate rather than looping.
- When escalating, use the escalate_to_human tool to pass full context so the customer doesn't have to repeat themselves."""


class Agent:
    def __init__(self, model: str = AGENT_MODEL):
        self._client = anthropic.Anthropic()
        self._model = model
        self._history: list[dict] = []
        self._tracer = Tracer()

    def reset(self):
        self._history = []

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
