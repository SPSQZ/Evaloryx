from __future__ import annotations

from app.citations import build_validated_permalink
from app.core.models import (
    Discovery,
    EvidenceReport,
    SourceKind,
    SourceRecord,
)


class EvidenceValidator:
    """Validates every source citation against retrieved file text and enforces evidence grounding."""

    @staticmethod
    def build_source_record(
        *,
        source_id: str,
        candidate_id: str,
        repository: str,
        commit: str,
        path: str,
        content: str,
        start_line: int,
        end_line: int,
        symbol: str | None = None,
        kind: SourceKind = "code",
        illustrative: bool = False,
    ) -> SourceRecord | None:
        lines = content.splitlines()
        if not lines:
            return None

        clamped_start = max(1, min(start_line, len(lines)))
        clamped_end = max(clamped_start, min(end_line, len(lines)))
        # Keep excerpt bounded to 80 lines for clean payload sizes
        excerpt_end = min(clamped_end, clamped_start + 79)
        excerpt = lines[clamped_start - 1 : excerpt_end]
        if not excerpt:
            return None

        permalink: str | None = None
        if not illustrative:
            permalink = build_validated_permalink(
                repo=repository,
                sha=commit,
                path=path,
                first=clamped_start,
                last=clamped_end,
                total_lines=len(lines),
            )

        return SourceRecord(
            id=source_id,
            candidate_id=candidate_id,
            path=path,
            symbol=symbol,
            start_line=clamped_start,
            end_line=clamped_end,
            lines=excerpt,
            kind=kind,
            permalink=permalink,
        )

    @staticmethod
    def enforce_report_integrity(report: EvidenceReport) -> EvidenceReport:
        """Ensure no finding or discovery asserts supported/contradicted without valid SourceRecords."""
        valid_source_ids = {s.id for s in report.sources}

        for cand in report.candidates:
            for finding in cand.findings:
                finding.sources = [sid for sid in finding.sources if sid in valid_source_ids]
                if finding.verdict in {"supported", "contradicted"} and not finding.sources:
                    finding.verdict = "unknown"
                    finding.evidence_type = "unknown"
                    finding.reason = (
                        f"{finding.reason} (Downgraded to unknown: no validated source citation remained.)"
                    )

        verified_discoveries: list[Discovery] = []
        for disc in report.discoveries:
            disc.sources = [sid for sid in disc.sources if sid in valid_source_ids]
            if disc.sources:
                verified_discoveries.append(disc)
        report.discoveries = verified_discoveries

        for iface in report.interfaces:
            iface.sources = [sid for sid in iface.sources if sid in valid_source_ids]

        return report
