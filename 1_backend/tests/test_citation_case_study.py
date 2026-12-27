import pytest

from app.demo.citation_case_study import run_citation_case_study


@pytest.mark.asyncio
async def test_citation_case_study_matches_blueprint_decisions():
    report = await run_citation_case_study()
    assert report.illustrative is True
    assert all(s.permalink is None for s in report.sources)

    by_id = {c.id: c for c in report.candidates}

    # A: Contradiction on R3 (scan -> record -> requests.post) and R1 unknown (missing parser)
    a_findings = {f.requirement_id: f for f in by_id["A"].findings}
    assert a_findings["R3"].verdict == "contradicted"
    assert a_findings["R1"].verdict == "unknown"

    # B: Supports R1, R3, P1 (decorators), P2 (stdlib)
    b_findings = {f.requirement_id: f for f in by_id["B"].findings}
    assert b_findings["R1"].verdict == "supported"
    assert b_findings["R3"].verdict == "supported"
    assert b_findings["P1"].verdict == "supported"
    assert b_findings["P2"].verdict == "supported"

    # C: Rejected on R1 (misses AsyncFunctionDef) and P1 (misses decorators)
    c_findings = {f.requirement_id: f for f in by_id["C"].findings}
    assert c_findings["R1"].verdict == "contradicted"
    assert c_findings["P1"].verdict == "contradicted"

    # E: Supports R1, R3, P2 but misses decorators (P1 contradicted)
    e_findings = {f.requirement_id: f for f in by_id["E"].findings}
    assert e_findings["R1"].verdict == "supported"
    assert e_findings["P1"].verdict == "contradicted"

    # D: Supports R2 (permalink), R3, P2
    d_findings = {f.requirement_id: f for f in by_id["D"].findings}
    assert d_findings["R2"].verdict == "supported"

    # Discoveries: contradiction for A and hidden capability for B
    disc_kinds = {(d.candidate_id, d.kind) for d in report.discoveries}
    assert ("A", "contradiction") in disc_kinds
    assert ("B", "hidden") in disc_kinds

    # Interface adapter B -> D detected
    b_to_d = [i for i in report.interfaces if i.from_ == "B" and i.to == "D"]
    assert len(b_to_d) == 1
    assert b_to_d[0].state == "adapter"
    assert "first - 1" in b_to_d[0].change

    # R4 missing React view flagged in feature gaps
    r4_gap = next(g for g in report.feature_gaps if g.requirement_id == "R4")
    assert r4_gap.status == "missing"
