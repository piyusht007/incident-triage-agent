import anyio

from triage.agent import TriageAgent, extract_citations
from triage.llm import LLMResponse, MockProvider, ToolCall, detect_service
from triage.tool_client import LocalToolClient


def _run(toolbox, question, provider=None):
    agent = TriageAgent(provider or MockProvider(), LocalToolClient(toolbox))
    return anyio.run(agent.run, question)


def test_detect_service():
    assert detect_service("payments-api p99 is high") == "payments-api"
    assert detect_service("the RabbitMQ queue is backing up") == "orders-worker"
    assert detect_service("something is weird") is None


def test_agent_queries_logs_and_cites_runbooks(toolbox):
    result = _run(toolbox, "payments-api p99 latency for POST /v1/charges is 1.4 seconds, what do I do?")
    tools = [t["tool"] for t in result.tool_trace]
    assert tools[:2] == ["search_runbooks", "query_logs"]
    assert "Log evidence" in result.answer
    assert result.citations, result.answer
    assert result.grounded_ratio == 1.0
    assert any(c["runbook_id"] == "payments-api-latency" and c["section"] == "mitigation" for c in result.citations)


def test_agent_fetches_incident_then_logs_for_its_service(toolbox):
    result = _run(toolbox, "Please triage INC-1003")
    calls = [(t["step"], t["tool"], t["arguments"]) for t in result.tool_trace]
    assert (1, "get_incident", {"incident_id": "INC-1003"}) in calls
    assert any(step == 2 and tool == "query_logs" and args["service"] == "api-gateway" for step, tool, args in calls)
    assert "INC-1003" in result.answer


def test_answer_is_deterministic(toolbox):
    q = "Redis evictions are logging users out"
    assert _run(toolbox, q).answer == _run(toolbox, q).answer


def test_ungrounded_citations_are_flagged():
    retrieved = [{"runbook_id": "tls-cert-expiry", "section_slug": "mitigation"}]
    cites = extract_citations("Renew it [tls-cert-expiry#mitigation]. Also [made-up#section].", retrieved)
    assert [c["grounded"] for c in cites] == [True, False]


class LoopingProvider:
    """A misbehaving model that never stops calling tools."""

    name = "looping"

    def __init__(self):
        self.calls = 0

    def complete(self, messages, tools):
        self.calls += 1
        if tools:
            return LLMResponse(None, [ToolCall(f"c{self.calls}", "search_runbooks", {"query": "dns"})])
        return LLMResponse("Forced final answer [dns-resolution-failures#mitigation]")


def test_agent_step_budget_forces_final_answer(toolbox):
    provider = LoopingProvider()
    result = TriageAgent(provider, LocalToolClient(toolbox), max_steps=3)
    out = anyio.run(result.run, "dns is broken")
    assert out.steps == 3
    assert out.answer.startswith("Forced final answer")
    assert provider.calls == 3
