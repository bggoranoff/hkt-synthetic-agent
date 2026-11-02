import json
import os
import pytest
from unittest.mock import patch, MagicMock
from src.agent import Agent, SYSTEM_PROMPT

def test_system_prompt_contains_key_instructions():
    assert "ShopFlow" in SYSTEM_PROMPT
    assert "get_customer_profile" in SYSTEM_PROMPT
    assert "check_policy" in SYSTEM_PROMPT
    assert "empathy" in SYSTEM_PROMPT.lower() or "feelings" in SYSTEM_PROMPT.lower()
    assert "escalat" in SYSTEM_PROMPT.lower()
    assert "alternative" in SYSTEM_PROMPT.lower()

def _make_text_response(text):
    resp = MagicMock()
    block = MagicMock()
    block.type = "text"
    block.text = text
    resp.content = [block]
    resp.stop_reason = "end_turn"
    resp.model = "claude-haiku-4-5-20251001"
    resp.usage = MagicMock()
    resp.usage.input_tokens = 100
    resp.usage.output_tokens = 50
    return resp

def _make_tool_response(tool_name, tool_args):
    resp = MagicMock()
    block = MagicMock()
    block.type = "tool_use"
    block.id = "tool_123"
    block.name = tool_name
    block.input = tool_args
    resp.content = [block]
    resp.stop_reason = "tool_use"
    resp.model = "claude-haiku-4-5-20251001"
    resp.usage = MagicMock()
    resp.usage.input_tokens = 100
    resp.usage.output_tokens = 50
    return resp

@patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key"})
def test_agent_simple_text_response():
    agent = Agent()
    mock_client = MagicMock()
    agent._client = mock_client
    mock_client.messages.create.return_value = _make_text_response("Hello! How can I help you?")

    response, trace = agent.chat("Hi there")
    assert response == "Hello! How can I help you?"
    assert trace is not None
    spans = trace["resourceSpans"][0]["scopeSpans"][0]["spans"]
    assert len(spans) >= 2

@patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key"})
def test_agent_tool_use_flow():
    agent = Agent()
    mock_client = MagicMock()
    agent._client = mock_client
    mock_client.messages.create.side_effect = [
        _make_tool_response("check_policy", {"policy_type": "refund"}),
        _make_text_response("Our refund policy allows returns within 14 days."),
    ]

    response, trace = agent.chat("What's your refund policy?")
    assert "14" in response
    spans = trace["resourceSpans"][0]["scopeSpans"][0]["spans"]
    span_names = [s["name"] for s in spans]
    assert any("check_policy" in n for n in span_names)

@patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key"})
def test_agent_multi_turn():
    agent = Agent()
    mock_client = MagicMock()
    agent._client = mock_client
    mock_client.messages.create.return_value = _make_text_response("Hello!")

    agent.chat("Hi")
    assert len(agent._history) == 2

    mock_client.messages.create.return_value = _make_text_response("Sure, I can help with that.")
    agent.chat("I need help")
    assert len(agent._history) == 4
