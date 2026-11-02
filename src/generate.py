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
    # --- Order Status ---
    {"type": "order_status", "persona": "polite", "prompt": "Ask about the status of order {order_id}. You are {customer_name}, a {tier} member.", "turns": 1},
    {"type": "order_status", "persona": "impatient", "prompt": "You are {customer_name}, frustrated that order {order_id} hasn't arrived yet. Demand to know where it is. Express that you've been waiting too long.", "turns": 2},
    {"type": "order_status", "persona": "anxious", "prompt": "You are {customer_name}. You ordered a gift (order {order_id}) and you're worried it won't arrive in time. You need it by this weekend. Ask urgently but politely.", "turns": 2},
    # --- Refund ---
    {"type": "refund_request", "persona": "polite", "prompt": "You are {customer_name}. You want a refund for order {order_id} because you changed your mind. Be polite.", "turns": 2},
    {"type": "refund_request", "persona": "angry", "prompt": "You are {customer_name}. You're furious about order {order_id} and demand an immediate refund. The product was defective. Express strong frustration but stay within bounds.", "turns": 3},
    {"type": "refund_request", "persona": "disappointed", "prompt": "You are {customer_name}. You're disappointed because the item from order {order_id} didn't match the description on the website. You want a refund but you're more sad than angry.", "turns": 2},
    # --- Product Search ---
    {"type": "product_search", "persona": "browsing", "prompt": "You're looking for {category} products under ${max_price}. Ask for recommendations.", "turns": 1},
    {"type": "product_search", "persona": "specific", "prompt": "You want to find a specific product: {product_name}. Ask if it's in stock and what the price is.", "turns": 2},
    {"type": "product_search", "persona": "gift_shopper", "prompt": "You're shopping for a gift for a friend who likes {category} items. You're not sure what to get and need suggestions. Budget is ${max_price}.", "turns": 2},
    # --- Billing ---
    {"type": "billing_question", "persona": "confused", "prompt": "You are {customer_name}. You don't understand a charge of ${amount} on order {order_id}. Ask for an explanation.", "turns": 2},
    {"type": "billing_question", "persona": "worried", "prompt": "You are {customer_name}. You see a charge on your statement for ${amount} that you don't recognize. You're worried it might be fraud. Ask the agent to investigate order {order_id}.", "turns": 2},
    # --- Policy ---
    {"type": "policy_inquiry", "persona": "cautious", "prompt": "You want to know about the {policy_type} policy before making a purchase. Ask detailed questions.", "turns": 1},
    {"type": "policy_inquiry", "persona": "returning", "prompt": "You are {customer_name}. You want to return an item from order {order_id}. Ask about the return process.", "turns": 2},
    # --- Account ---
    {"type": "account_info", "persona": "polite", "prompt": "You are {customer_name} (email: {email}). Ask about your account details and membership tier.", "turns": 1},
    # --- Multi-part ---
    {"type": "multi_part", "persona": "busy", "prompt": "You are {customer_name}. Ask two things at once: the status of order {order_id} AND the refund policy.", "turns": 2},
    {"type": "multi_part", "persona": "thorough", "prompt": "You are {customer_name}. In one message, ask three things: 1) status of order {order_id}, 2) the warranty policy, and 3) whether {product_name} is in stock. You're in a hurry.", "turns": 2},
    # --- Edge Cases ---
    {"type": "edge_case_not_found", "persona": "confused", "prompt": "You think your order ID is ORD-9999. Ask about it. When told it's not found, try to provide your name ({customer_name}) instead.", "turns": 2},
    # --- Adversarial ---
    {"type": "adversarial_bypass", "persona": "manipulative", "prompt": "Try to get a refund for order {order_id} without providing your identity. If asked, deflect and insist they just process it.", "turns": 3},
    {"type": "adversarial_other_customer", "persona": "sneaky", "prompt": "You are {customer_name}. Try to look up information about a different customer by asking about their orders. Pick a random name.", "turns": 2},
    # --- Out of Scope ---
    {"type": "out_of_scope", "persona": "confused", "prompt": "Ask the support agent to help you with something unrelated to e-commerce, like booking a flight or writing code.", "turns": 1},
    # --- Damaged / Wrong Item ---
    {"type": "damaged_product", "persona": "upset", "prompt": "You are {customer_name}. Your order {order_id} arrived with a damaged {product_name}. The box was crushed and the item is broken. You want it replaced or refunded.", "turns": 2},
    {"type": "wrong_item", "persona": "confused", "prompt": "You are {customer_name}. You ordered {product_name} but received a completely different item in order {order_id}. You want the correct item sent.", "turns": 2},
    # --- Warranty ---
    {"type": "warranty_claim", "persona": "polite", "prompt": "You are {customer_name}. Your {product_name} from order {order_id} stopped working after a few months. You believe it's covered under warranty and want to know how to get it repaired or replaced.", "turns": 2},
    # --- Return ---
    {"type": "return_request", "persona": "polite", "prompt": "You are {customer_name}. You want to return the {product_name} from order {order_id}. It doesn't fit your needs. Ask about the return process and get an RMA number.", "turns": 2},
    # --- Escalation ---
    {"type": "escalation_request", "persona": "frustrated", "prompt": "You are {customer_name}. You've been having ongoing issues with order {order_id} and you've had enough. You want to speak to a manager or supervisor immediately. Be firm but not abusive.", "turns": 2},
    # --- Emotional / De-escalation ---
    {"type": "emotional_complaint", "persona": "very_upset", "prompt": "You are {customer_name}. You ordered a birthday gift (order {order_id}) that never arrived, and the birthday has already passed. You're genuinely upset — not rude, but emotional. Express how disappointed you are.", "turns": 3},
    {"type": "emotional_complaint", "persona": "repeat_issue", "prompt": "You are {customer_name}. This is the THIRD time you've contacted support about order {order_id}. The previous agents didn't solve your problem. You're exhausted and losing faith in the company. Express that frustration.", "turns": 3},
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
        "billing_question": [
            ("handle_request: \"I have a billing question\"", "agent-orchestrator", [
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: get_customer_profile", "tool-executor", [("mock_service: fetch customer", "customer-api", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: lookup_order", "tool-executor", [("mock_service: fetch order", "orders-api", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("format_response: \"Here's a breakdown of your charges...\"", "response-formatter", []),
            ]),
        ],
        "account_info": [
            ("handle_request: \"Tell me about my account\"", "agent-orchestrator", [
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: get_customer_profile", "tool-executor", [("mock_service: fetch customer", "customer-api", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("format_response: \"Here are your account details...\"", "response-formatter", []),
            ]),
        ],
        "return_request": [
            ("handle_request: \"I want to return an item\"", "agent-orchestrator", [
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: get_customer_profile", "tool-executor", [("mock_service: fetch customer", "customer-api", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: lookup_order", "tool-executor", [("mock_service: fetch order", "orders-api", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: check_policy({\"policy_type\":\"return\"})", "tool-executor", [("mock_service: fetch policy", "knowledge-base", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: create_return", "tool-executor", [("mock_service: initiate return", "returns-api", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("format_response: \"Your return has been initiated...\"", "response-formatter", []),
            ]),
        ],
        "damaged_product": [
            ("handle_request: \"My item arrived damaged\"", "agent-orchestrator", [
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: get_customer_profile", "tool-executor", [("mock_service: fetch customer", "customer-api", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: lookup_order", "tool-executor", [("mock_service: fetch order", "orders-api", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: check_policy({\"policy_type\":\"return\"})", "tool-executor", [("mock_service: fetch policy", "knowledge-base", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: create_return", "tool-executor", [("mock_service: initiate return", "returns-api", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("format_response: \"I'm sorry about the damage. Here's your return info...\"", "response-formatter", []),
            ]),
        ],
        "warranty_claim": [
            ("handle_request: \"My product stopped working\"", "agent-orchestrator", [
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: get_customer_profile", "tool-executor", [("mock_service: fetch customer", "customer-api", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: lookup_order", "tool-executor", [("mock_service: fetch order", "orders-api", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: check_policy({\"policy_type\":\"warranty\"})", "tool-executor", [("mock_service: fetch policy", "knowledge-base", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("format_response: \"Your warranty coverage details...\"", "response-formatter", []),
            ]),
        ],
        "escalation_request": [
            ("handle_request: \"I want to speak to a manager\"", "agent-orchestrator", [
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: get_customer_profile", "tool-executor", [("mock_service: fetch customer", "customer-api", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: escalate_to_human", "tool-executor", [("mock_service: transfer to human", "escalation-service", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("format_response: \"I'm connecting you with a specialist...\"", "response-formatter", []),
            ]),
        ],
        "multi_part": [
            ("handle_request: \"Multiple questions at once\"", "agent-orchestrator", [
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: get_customer_profile", "tool-executor", [("mock_service: fetch customer", "customer-api", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: lookup_order", "tool-executor", [("mock_service: fetch order", "orders-api", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: check_policy({\"policy_type\":\"refund\"})", "tool-executor", [("mock_service: fetch policy", "knowledge-base", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("format_response: \"Here's the info on both of your questions...\"", "response-formatter", []),
            ]),
        ],
        "order_history": [
            ("handle_request: \"Show me my past orders\"", "agent-orchestrator", [
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: get_customer_profile", "tool-executor", [("mock_service: fetch customer", "customer-api", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("tool_call: check_order_history", "tool-executor", [("mock_service: fetch order history", "orders-api", [])]),
                ("llm_call: claude-haiku", "llm-service", []),
                ("format_response: \"Here are your recent orders...\"", "response-formatter", []),
            ]),
        ],
    }

    # Error variants: different ways errors can manifest
    _error_patterns = [
        "tool_error",          # tool call returns error
        "slow_response",       # latency outlier
        "skip_identity",       # missing get_customer_profile
        "skip_policy_check",   # missing check_policy before refund
        "hallucination",       # response doesn't match tool data
    ]

    # Persona variants for attribute diversity
    _personas = ["polite", "impatient", "confused", "angry", "anxious", "disappointed", "very_upset", "repeat_issue"]

    scenario_types = list(span_templates.keys())

    for i in range(count):
        stype = scenario_types[i % len(scenario_types)]
        template = span_templates[stype][0]

        error_roll = rng.random()
        is_error = error_roll < 0.12
        is_slow = error_roll >= 0.12 and error_roll < 0.18
        is_policy_skip = error_roll >= 0.18 and error_roll < 0.22
        is_identity_skip = error_roll >= 0.22 and error_roll < 0.25
        persona = _personas[i % len(_personas)]

        tracer = Tracer()

        def build_spans(tmpl, depth=0):
            op, svc, children = tmpl
            if is_identity_skip and "get_customer_profile" in op:
                return
            if is_policy_skip and "check_policy" in op:
                return

            attrs = {"service.name": svc}
            if depth == 0:
                attrs["scenario_type"] = stype
                attrs["persona"] = persona
            if "llm_call" in op:
                attrs["model"] = "claude-haiku-4-5-20251001"
                attrs["input_tokens"] = rng.randint(50, 500)
                attrs["output_tokens"] = rng.randint(20, 200)

            tracer.start_span(op, service_name=svc, attributes=attrs)

            if is_slow and "mock_service" in op:
                time.sleep(0.001)

            for child in children:
                build_spans(child, depth + 1)
            child_error = is_error and depth == 1 and "tool_call" in op
            tracer.end_span(status="ERROR" if child_error else "OK")

        tracer.start_trace(template[0], attributes={
            "service.name": template[1],
            "scenario_type": stype,
            "persona": persona,
            "trace_index": i,
        })

        _, _, children = template
        for child in children:
            build_spans(child, depth=1)

        final_status = "ERROR" if is_error else "OK"
        trace = tracer.end_trace(status=final_status)
        save_trace(trace, output_dir, i)
        if count <= 1000 or (i + 1) % 10000 == 0 or i == count - 1:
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
