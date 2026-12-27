import json
import pytest

from app.services.llm import ConfigurableLLMClient


class MockLLMTransport:
    def __init__(self, response_json: str | None = None, fail: bool = False):
        self.response_json = response_json or "{}"
        self.fail = fail
        self.calls = 0

    async def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        self.calls += 1
        if self.fail:
            raise RuntimeError("Provider unavailable")
        return self.response_json


@pytest.mark.asyncio
async def test_llm_grounding_rejects_hallucinated_source_ids_and_respects_local_only():
    transport = MockLLMTransport(
        response_json=json.dumps(
            {
                "summary": "Evaluation",
                "verdicts": [
                    {
                        "requirement_id": "R1",
                        "verdict": "supported",
                        "reason": "Claimed without valid ID",
                        "cited_source_ids": ["FAKE-999"],
                    },
                    {
                        "requirement_id": "R2",
                        "verdict": "supported",
                        "reason": "Grounded in C1-S1",
                        "cited_source_ids": ["C1-S1"],
                    },
                ],
                "hidden_notes": [],
                "adaptation_ideas": [],
            }
        )
    )
    client = ConfigurableLLMClient(transport=transport)

    # local_only=True must block LLM calls completely
    blocked = await client.evaluate_candidate(
        query="test",
        requirements=[{"id": "R1", "text": "test"}],
        candidate_id="C1",
        repository="owner/repo",
        sources=[{"id": "C1-S1", "path": "a.py", "start_line": 1, "end_line": 2, "lines": ["def f(): pass"]}],
        static_summary="ok",
        local_only=True,
    )
    assert blocked is None
    assert transport.calls == 0

    # Normal call strips hallucinated FAKE-999 and downgrades R1 to unknown while preserving R2
    res = await client.evaluate_candidate(
        query="test",
        requirements=[{"id": "R1", "text": "test"}, {"id": "R2", "text": "test2"}],
        candidate_id="C1",
        repository="owner/repo",
        sources=[{"id": "C1-S1", "path": "a.py", "start_line": 1, "end_line": 2, "lines": ["def f(): pass"]}],
        static_summary="ok",
        local_only=False,
    )
    assert res is not None
    by_id = {v.requirement_id: v for v in res.verdicts}
    assert by_id["R1"].verdict == "unknown"
    assert by_id["R2"].verdict == "supported"


@pytest.mark.asyncio
async def test_llm_provider_failure_degrades_gracefully():
    client = ConfigurableLLMClient(transport=MockLLMTransport(fail=True))
    res = await client.evaluate_candidate(
        query="test",
        requirements=[],
        candidate_id="C1",
        repository="owner/repo",
        sources=[{"id": "C1-S1", "path": "a.py", "start_line": 1, "end_line": 1, "lines": ["x = 1"]}],
        static_summary="ok",
        local_only=False,
    )
    assert res is None
