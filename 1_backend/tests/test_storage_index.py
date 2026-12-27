from app.core.storage import SQLiteStorage


def test_sqlite_knowledge_index_hit_and_dependency_invalidation(tmp_path):
    db_file = str(tmp_path / "test.db")
    storage = SQLiteStorage(db_file)

    storage.put_knowledge(
        repo="owner/repo",
        commit_sha="abc1234",
        path="indexer.py",
        symbol="scan",
        analysis_version="1.0.0",
        assumptions_hash="hash1",
        content_hash="ch_indexer_1",
        payload={"verdict": "supported"},
        dependencies=[("owner/repo", "metrics.py")],
    )
    storage.put_knowledge(
        repo="owner/repo",
        commit_sha="abc1234",
        path="metrics.py",
        symbol="record",
        analysis_version="1.0.0",
        assumptions_hash="hash1",
        content_hash="ch_metrics_1",
        payload={"network": False},
        dependencies=[],
    )

    hit = storage.get_knowledge("owner/repo", "abc1234", "indexer.py", "scan", "1.0.0", "hash1")
    assert hit is not None
    assert hit["payload"]["verdict"] == "supported"

    # Unchanged content hash does not invalidate
    assert storage.invalidate_path("owner/repo", "metrics.py", "ch_metrics_1") == 0

    # Changed helper invalidates both metrics.py and dependent indexer.py
    deleted = storage.invalidate_path("owner/repo", "metrics.py", "ch_metrics_2")
    assert deleted >= 2
    assert storage.get_knowledge("owner/repo", "abc1234", "indexer.py", "scan", "1.0.0", "hash1") is None
