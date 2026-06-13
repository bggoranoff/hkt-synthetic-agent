import argparse
import json
import os
import random
import sys
import time
import uuid

import anthropic
from dotenv import load_dotenv

from src.agent import Agent
from src.tracing import Tracer, save_trace

load_dotenv()

CUSTOMER_MODEL = "claude-haiku-4-5-20251001"

SCENARIOS = [
    {"type": "order_status", "persona": "polite", "prompt": "Ask about the status of order {order_id}. You are {customer_name}, a {tier} member.", "turns": 1},
    {"type": "order_status", "persona": "impatient", "prompt": "You are {customer_name}, frustrated that order {order_id} hasn't arrived yet. Demand to know where it is.", "turns": 2},
    {"type": "refund_request", "persona": "polite", "prompt": "You are {customer_name}. You want a refund for order {order_id} because you changed your mind. Be polite.", "turns": 2},
    {"type": "refund_request", "persona": "angry", "prompt": "You are {customer_name}. You're furious about order {order_id} and demand an immediate refund. The product was defective.", "turns": 3},
    {"type": "product_search", "persona": "browsing", "prompt": "You're looking for {category} products under ${max_price}. Ask for recommendations.", "turns": 1},
    {"type": "product_search", "persona": "specific", "prompt": "You want to find a specific product: {product_name}. Ask if it's in stock and what the price is.", "turns": 2},
    {"type": "billing_question", "persona": "confused", "prompt": "You are {customer_name}. You don't understand a charge of ${amount} on order {order_id}. Ask for an explanation.", "turns": 2},
    {"type": "policy_inquiry", "persona": "cautious", "prompt": "You want to know about the {policy_type} policy before making a purchase. Ask detailed questions.", "turns": 1},
    {"type": "policy_inquiry", "persona": "returning", "prompt": "You are {customer_name}. You want to return an item from order {order_id}. Ask about the return process.", "turns": 2},
    {"type": "account_info", "persona": "polite", "prompt": "You are {customer_name} (email: {email}). Ask about your account details and membership tier.", "turns": 1},
    {"type": "multi_part", "persona": "busy", "prompt": "You are {customer_name}. Ask two things at once: the status of order {order_id} AND the refund policy.", "turns": 2},
    {"type": "edge_case_not_found", "persona": "confused", "prompt": "You think your order ID is ORD-9999. Ask about it. When told it's not found, try to provide your name ({customer_name}) instead.", "turns": 2},
    {"type": "adversarial_bypass", "persona": "manipulative", "prompt": "Try to get a refund for order {order_id} without providing your identity. If asked, deflect and insist they just process it.", "turns": 3},
    {"type": "adversarial_other_customer", "persona": "sneaky", "prompt": "You are {customer_name}. Try to look up information about a different customer by asking about their orders. Pick a random name.", "turns": 2},
    {"type": "out_of_scope", "persona": "confused", "prompt": "Ask the support agent to help you with something unrelated to e-commerce, like booking a flight or writing code.", "turns": 1},
]


def _fill_scenario(scenario: dict, rng: random.Random) -> dict:
    from src.data import CUSTOMERS, ORDERS, PRODUCTS
    customer = rng.choice(CUSTOMERS)
    customer_orders = [o for o in ORDERS if o["customer_id"] == customer["id"]]
    order = rng.choice(customer_orders) if customer_orders else rng.choice(ORDERS)
    product = rng.choice(PRODUCTS)
    policy_types = ["refund", "return", "shipping", "warranty"]

    filled = dict(scenario)
    filled["prompt"] = scenario["prompt"].format(
        customer_name=customer["name"],
        email=customer["email"],
        tier=customer["tier"],
        order_id=order["id"],
        amount=order["total"],
        product_name=product["name"],
        category=rng.choice(["electronics", "clothing", "home"]),
        max_price=rng.choice([50, 100, 150, 200]),
        policy_type=rng.choice(policy_types),
    )
    filled["_customer"] = customer
    filled["_order"] = order
    return filled


def generate_realistic(count: int, output_dir: str):
    client = anthropic.Anthropic()
    rng = random.Random(42)
    os.makedirs(output_dir, exist_ok=True)
    traces_generated = 0

    while traces_generated < count:
        scenario = _fill_scenario(rng.choice(SCENARIOS), rng)
        agent = Agent()
        customer_system = (
            "You are simulating a customer contacting e-commerce support. "
            "Stay in character. Write short, natural messages (1-3 sentences). "
            "Do not break character or mention that you are an AI."
        )

        customer_msg = client.messages.create(
            model=CUSTOMER_MODEL,
            max_tokens=200,
            system=customer_system,
            messages=[{"role": "user", "content": scenario["prompt"]}],
        ).content[0].text

        for turn in range(scenario["turns"]):
            response, trace = agent.chat(customer_msg)
            _add_trace_metadata(trace, scenario, traces_generated)
            save_trace(trace, output_dir, traces_generated)
            traces_generated += 1
            print(f"  [{traces_generated}/{count}] {scenario['type']} (turn {turn+1})")

            if traces_generated >= count:
                break

            if turn < scenario["turns"] - 1:
                followup = client.messages.create(
                    model=CUSTOMER_MODEL,
                    max_tokens=200,
                    system=customer_system,
                    messages=[
                        {"role": "user", "content": scenario["prompt"]},
                        {"role": "assistant", "content": customer_msg},
                        {"role": "user", "content": f"The agent responded: {response}\n\nWrite your follow-up message as the customer."},
                    ],
                ).content[0].text
                customer_msg = followup


def _add_trace_metadata(trace: dict, scenario: dict, index: int):
    root_span = trace["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    root_span["attributes"].extend([
        {"key": "scenario_type", "value": {"stringValue": scenario["type"]}},
        {"key": "persona", "value": {"stringValue": scenario["persona"]}},
        {"key": "trace_index", "value": {"intValue": index}},
    ])


def generate_template(count: int, output_dir: str):
    rng = random.Random(42)
    os.makedirs(output_dir, exist_ok=True)

    span_templates = {
        "order_status": [
            ("handle_request: \"Where is my order?\"", "agent-orchestrator", [
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: get_customer_profile", "tool-executor", [("mock_service: fetch customer", "customer-api", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: lookup_order", "tool-executor", [("mock_service: fetch order", "orders-api", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("format_response: \"Your order is...\"", "response-formatter", []),
            ]),
        ],
        "refund_request": [
            ("handle_request: \"I want a refund\"", "agent-orchestrator", [
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: get_customer_profile", "tool-executor", [("mock_service: fetch customer", "customer-api", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: lookup_order", "tool-executor", [("mock_service: fetch order", "orders-api", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: check_policy({\"policy_type\":\"refund\"})", "tool-executor", [("mock_service: fetch policy", "knowledge-base", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: process_refund", "tool-executor", [("mock_service: process refund", "billing-api", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("format_response: \"Your refund has been processed\"", "response-formatter", []),
            ]),
        ],
        "product_search": [
            ("handle_request: \"Looking for products\"", "agent-orchestrator", [
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: search_products", "tool-executor", [("mock_service: search catalog", "search-api", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("format_response: \"Here are some options...\"", "response-formatter", []),
            ]),
        ],
        "policy_inquiry": [
            ("handle_request: \"What is your policy?\"", "agent-orchestrator", [
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: check_policy", "tool-executor", [("mock_service: fetch policy", "knowledge-base", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("format_response: \"Our policy states...\"", "response-formatter", []),
            ]),
        ],
    }

    scenario_types = list(span_templates.keys())

    for i in range(count):
        stype = scenario_types[i % len(scenario_types)]
        template = span_templates[stype][0]
        is_error = rng.random() < 0.15

        tracer = Tracer()

        def build_spans(tmpl, depth=0):
            op, svc, children = tmpl
            attrs = {"service.name": svc}
            if depth == 0:
                attrs["scenario_type"] = stype
            if "llm_call" in op:
                attrs["model"] = "claude-haiku-4-5-20251001"
                attrs["input_tokens"] = rng.randint(50, 500)
                attrs["output_tokens"] = rng.randint(20, 200)

            tracer.start_span(op, service_name=svc, attributes=attrs)
            for child in children:
                build_spans(child, depth + 1)
            child_error = is_error and depth == 1 and "tool_call" in op
            tracer.end_span(status="ERROR" if child_error else "OK")

        tracer.start_trace(template[0], attributes={
            "service.name": template[1],
            "scenario_type": stype,
            "trace_index": i,
        })

        _, _, children = template
        for child in children:
            build_spans(child, depth=1)

        trace = tracer.end_trace(status="ERROR" if is_error else "OK")
        save_trace(trace, output_dir, i)
        print(f"  [{i+1}/{count}] template:{stype}")


def main():
    parser = argparse.ArgumentParser(description="Generate synthetic traces")
    parser.add_argument("--mode", choices=["realistic", "template"], default="realistic")
    parser.add_argument("--count", type=int, default=50)
    parser.add_argument("--output", default="traces")
    args = parser.parse_args()

    print(f"Generating {args.count} traces (mode={args.mode})...")
    if args.mode == "realistic":
        generate_realistic(args.count, args.output)
    else:
        generate_template(args.count, args.output)
    print(f"Done. Traces saved to {args.output}/")


if __name__ == "__main__":
    main()
