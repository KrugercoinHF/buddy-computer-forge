import json
import pytest

from buddy.intelligence_pipeline import (
    BraveSearchProvider, OpenAIResponsesSpecialist, PipelineError, ResearchEvidence,
    boardroom_recommendation_payload, create_knowledge_approval,
    create_research_approval, execute_research, knowledge_resource,
    persist_discovery, configured_specialist_model,
)


class FakeClient:
    def __init__(self, status="APPROVED"):
        self.status = status
        self.calls = []
    def identity(self):
        self.calls.append(("identity",))
        return {"email": "agent@example.test", "role": "agent", "agent_profile_id": "research-agent-01"}
    def approved_agent(self, agent_id):
        self.calls.append(("profile", agent_id))
        if self.status != "APPROVED":
            raise PipelineError("Research agent profile is missing, suspended or not Owner-approved.")
        return {"id": agent_id, "role": "Research Specialist", "department_id": "intelligence"}
    def request_approval(self, **kwargs):
        self.calls.append(("approval", kwargs))
        return "approval-123"
    def consume_research_approval(self, approval_id, resource):
        self.calls.append(("consume", approval_id, resource))
        return {"status": "CONSUMED"}
    def submit_darkmatter(self, **kwargs):
        self.calls.append(("persist", kwargs))
        return {"record": {"id": "knowledge-123", "status": "PENDING_REVIEW"}}


class FakeProvider:
    def __init__(self):
        self.queries = []
    def search(self, query, *, count):
        self.queries.append((query, count))
        return [
            {"url": f"https://research.example/{len(self.queries)}a", "title": "Warrenvale research", "description": "Warrenvale artist community"},
            {"url": f"https://research.example/{len(self.queries)}b", "title": "Warrenvale archive", "description": "Warrenvale archive signals"},
        ]


def evidence_set():
    return [
        ResearchEvidence("evidence-1", "https://a.example/source", "A", "Warrenvale history",
                         "a" * 64, "2026-12-04T12:00:00+00:00", "research-agent-01", 0.8),
        ResearchEvidence("evidence-2", "https://b.example/source", "B", "Warrenvale archive",
                         "b" * 64, "2026-12-04T12:01:00+00:00", "research-agent-01", 0.8),
    ]


def test_research_plan_requires_approved_profile_and_creates_owner_request():
    client = FakeClient()
    result = create_research_approval(client, task_id="task-1", agent_id="research-agent-01",
                                      queries=["Warrenvale music history"])
    assert result["status"] == "AWAITING_OWNER_APPROVAL"
    assert result["approval_id"] == "approval-123"
    assert ("identity",) in client.calls
    assert any(call[0] == "approval" and call[1]["action_type"] == "RESEARCH_EXECUTION" for call in client.calls)


def test_research_plan_rejects_more_than_three_queries():
    with pytest.raises(PipelineError, match="1–3 queries"):
        create_research_approval(FakeClient(), task_id="task-1", agent_id="research-agent-01",
                                 queries=["a", "b", "c", "d"])


def test_unapproved_agent_profile_cannot_be_routed():
    with pytest.raises(PipelineError, match="not Owner-approved"):
        create_research_approval(FakeClient(status="SPEC"), task_id="task-1",
                                 agent_id="research-agent-01", queries=["query"])


def test_research_execution_consumes_owner_grant_before_provider_call():
    client, provider = FakeClient(), FakeProvider()
    evidence = execute_research(client, provider, task_id="task-2", agent_id="research-agent-01",
                                approval_id="owner-approved-id", queries=["one", "two"])
    assert len(evidence) == 4
    assert len(provider.queries) == 2
    consume_index = next(i for i, call in enumerate(client.calls) if call[0] == "consume")
    assert consume_index > next(i for i, call in enumerate(client.calls) if call[0] == "profile")
    assert all(item.agent_profile_id == "research-agent-01" for item in evidence)
    assert all(len(item.source_hash) == 64 for item in evidence)
    assert all(item.captured_at.endswith("+00:00") for item in evidence)


def test_knowledge_approval_is_separate_from_research_approval():
    client = FakeClient()
    evidence = evidence_set()
    result = create_knowledge_approval(client, task_id="task-3", term="Warrenvale",
                                       evidence=evidence, confidence=0.8)
    approval = next(call[1] for call in client.calls if call[0] == "approval")
    assert result["status"] == "AWAITING_OWNER_APPROVAL"
    assert approval["action_type"] == "KNOWLEDGE_INGESTION"
    assert "PENDING_REVIEW" in approval["rationale"]


def test_knowledge_resource_matches_canonical_contract():
    evidence = evidence_set()
    resource = knowledge_resource(task_id="task-4", term="Warrenvale", evidence=evidence, confidence=0.8)
    assert resource.startswith("darkmatter-ingestion:")
    assert len(resource.split(":")[-1]) == 64


def test_persist_requires_second_approval_and_keeps_source_metadata():
    client = FakeClient()
    evidence = evidence_set()
    result = persist_discovery(client, task_id="task-5", approval_id="ingest-approval",
                               term="Warrenvale", evidence=evidence, confidence=0.8)
    call = next(call[1] for call in client.calls if call[0] == "persist")
    assert result["record"]["status"] == "PENDING_REVIEW"
    assert call["approval_id"] == "ingest-approval"
    assert call["evidence"][0].source_hash == "a" * 64


def test_boardroom_payload_is_evidence_backed_and_unverified():
    payload = boardroom_recommendation_payload(
        task_id="task-6", term="Warrenvale", evidence=evidence_set(), confidence=0.8,
        knowledge_record_id="knowledge-6"
    )
    assert payload["decision_required"] == "FOUNDER_OWNER_REVIEW"
    assert payload["trust_state"] == "UNVERIFIED"
    assert len(payload["evidence"]) == 2


def test_brave_search_provider_bounds_result_count_and_safely_parses_response():
    class Raw:
        def read(self, limit, decode_content=True):
            return json.dumps({"web": {"results": [
                {"url": "https://source.example/a", "title": "A", "description": "snippet"},
                {"url": "http://insecure.example/b", "title": "B", "description": "not accepted"},
            ]}}).encode()
    class Response:
        status_code = 200
        raw = Raw()
    class Session:
        def get(self, url, **kwargs):
            self.kwargs = kwargs
            return Response()
    session = Session()
    provider = BraveSearchProvider("private-test-token", session=session)
    results = provider.search("bounded query", count=5)
    assert len(results) == 1
    assert results[0]["url"] == "https://source.example/a"
    assert session.kwargs["timeout"] == (2.0, 8.0)
    assert session.kwargs["allow_redirects"] is False
    assert session.kwargs["params"]["count"] == 5
    assert session.kwargs["headers"]["X-Subscription-Token"] == "private-test-token"


def test_provider_rejects_result_limit_above_policy():
    provider = BraveSearchProvider("private-test-token")
    with pytest.raises(PipelineError, match="per-query limit"):
        provider.search("query", count=20)

def test_openai_specialist_uses_stateless_bounded_responses_request():
    class Raw:
        def read(self, limit, decode_content=True):
            return json.dumps({
                "id": "resp-123",
                "model": "test-model",
                "output": [{
                    "type": "message",
                    "content": [{"type": "output_text", "text": "Evidence-linked analysis [evidence-1]."}],
                }],
                "usage": {"input_tokens": 400, "output_tokens": 120},
            }).encode()
    class Response:
        status_code = 200
        raw = Raw()
    class Session:
        def post(self, url, **kwargs):
            self.url = url
            self.kwargs = kwargs
            return Response()
    session = Session()
    agent = OpenAIResponsesSpecialist("test-api-key", "configured-model", session=session)
    result = agent.synthesize(specialist_role="Research Analyst", task_id="task-7", evidence=evidence_set())
    assert result["text"] == "Evidence-linked analysis [evidence-1]."
    assert result["storage"] == "disabled"
    assert result["output_tokens"] == 120
    assert session.url == "https://api.openai.com/v1/responses"
    assert session.kwargs["json"]["store"] is False
    assert session.kwargs["json"]["max_output_tokens"] == 900
    assert session.kwargs["timeout"] == (3.0, 15.0)
    assert session.kwargs["allow_redirects"] is False
    assert "test-api-key" in session.kwargs["headers"]["Authorization"]


def test_specialist_configuration_requires_key_and_model_pair(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("BUDDY_RESEARCH_SPECIALIST_MODEL", raising=False)
    assert configured_specialist_model() == ""
    monkeypatch.setenv("OPENAI_API_KEY", "configured-key")
    with pytest.raises(PipelineError, match="both"):
        configured_specialist_model()


def test_boardroom_payload_requires_one_agent_and_persisted_knowledge_record():
    evidence = evidence_set()
    payload = boardroom_recommendation_payload(
        task_id="task-live-1", term="cross-domain candidate",
        evidence=evidence, confidence=0.72, knowledge_record_id="knowledge-123",
        specialist_synthesis="Candidate synthesis citing evidence-1 and evidence-2.",
    )
    assert payload["agent_profile_id"] == "research-agent-01"
    assert payload["knowledge_record_id"] == "knowledge-123"
    assert payload["trust_state"] == "UNVERIFIED"
    assert payload["specialist_synthesis"].startswith("Candidate synthesis")
    with pytest.raises(PipelineError, match="persisted Knowledge Core record"):
        boardroom_recommendation_payload(
            task_id="task-live-1", term="cross-domain candidate",
            evidence=evidence, confidence=0.72, knowledge_record_id="",
        )
