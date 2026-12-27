import json
import pytest

from app.core.models import JobRequest
from app.services.analyzer import RepositoryAnalyzer, RepositorySnapshot
from app.services.llm import ConfigurableLLMClient
from app.services.requirements import build_requirements_and_queries


class MultiResponseLLM:
    def __init__(self, responses: list[str]):
        self.responses = responses
        self.idx = 0

    async def generate_json(self, system_prompt: str, user_prompt: str) -> str:
        out = self.responses[min(self.idx, len(self.responses) - 1)]
        self.idx += 1
        return out


@pytest.mark.asyncio
async def test_llm_requirement_decomposition_and_semantic_enrichment():
    decomp_json = json.dumps(
        {
            "requirements": [
                {
                    "id": "R2",
                    "scope": "extract",
                    "text": "Handle async function definitions without skipping decorators.",
                    "priority": "required",
                    "inputs": ["Python source"],
                    "outputs": ["Line span"],
                    "constraints": [],
                }
            ],
            "search_terms": ["AsyncFunctionDef", "decorator_list", "ast.walk"],
        }
    )
    eval_json = json.dumps(
        {
            "summary": "Matches async extractor",
            "verdicts": [
                {
                    "requirement_id": "R1",
                    "verdict": "supported",
                    "reason": "C1-S1 parses JSON locally using stdlib json.loads.",
                    "cited_source_ids": ["C1-S1"],
                }
            ],
            "hidden_notes": ["Uses Python standard library json module"],
            "adaptation_ideas": ["Wrap loads with explicit JSONDecodeError handling"],
        }
    )

    llm = ConfigurableLLMClient(transport=MultiResponseLLM([decomp_json, eval_json]))
    req = JobRequest(query="Find a safe JSON loader", local_only=False)
    reqs, queries = await build_requirements_and_queries(req, llm)
    assert any(r.origin == "assumption" and "decorators" in r.text for r in reqs)
    assert "AsyncFunctionDef" in queries

    analyzer = RepositoryAnalyzer(llm=llm)
    snap = RepositorySnapshot(
        candidate_id="C1",
        repository="owner/json-safe",
        commit="0123456789abcdef",
        files={"loader.py": "import json\n\ndef load_item(raw: str) -> dict:\n    return json.loads(raw)\n"},
    )
    report, _ = await analyzer.analyze_snapshots(
        request=req, requirements=reqs[:1], snapshots=[snap]
    )
    assert report.candidates[0].findings[0].verdict == "supported"
    assert "AI analysis:" in report.candidates[0].findings[0].reason or "C1-S1" in report.candidates[0].findings[0].reason


@pytest.mark.asyncio
async def test_integration_simulator_flags_async_sync_and_exception_risks():
    analyzer = RepositoryAnalyzer()
    req = JobRequest(
        query="Compose async producer with sync consumer",
        required=["Process data locally"],
        local_only=True,
    )
    from app.services.requirements import build_requirements

    reqs = build_requirements(req)
    s1 = RepositorySnapshot(
        candidate_id="C1",
        repository="owner/async-prod",
        commit="0123456789abcdef",
        scope="extract",
        files={
            "prod.py": "async def fetch_items(raw: str) -> list:\n    if not raw:\n        raise ValueError('empty')\n    return [raw]\n"
        },
    )
    s2 = RepositorySnapshot(
        candidate_id="C2",
        repository="owner/sync-cons",
        commit="fedcba9876543210",
        scope="link",
        files={"cons.py": "def format_items(items: list) -> str:\n    return ','.join(items)\n"},
    )
    report, _ = await analyzer.analyze_snapshots(request=req, requirements=reqs, snapshots=[s1, s2])
    async_iface = next((i for i in report.interfaces if i.from_ == "C1" and i.to == "C2"), None)
    assert async_iface is not None
    assert async_iface.state == "adapter"
    assert any("ValueError" in r for r in async_iface.risks)
