
import asyncio

import pytest

from app.services.knowledge_graph import extractor


class FakeCollection:
    def find(self, query):
        class Cursor:
            async def to_list(self, length):
                return []

        return Cursor()

    async def update_one(self, *args, **kwargs):
        pass

    async def insert_one(self, *args, **kwargs):
        pass


class FakeDB:
    def __init__(self):
        self.entities = FakeCollection()
        self.relationships = FakeCollection()
        self.knowledge_graphs = FakeCollection()


def mock_groq_configuration(monkeypatch):
    client_class = type(extractor.llm_client)

    monkeypatch.setattr(
        client_class,
        "configured",
        property(lambda self: True),
    )

    monkeypatch.setattr(
        client_class,
        "model",
        property(lambda self: "test-model"),
    )


@pytest.mark.asyncio
async def test_groq_extraction_runs_with_max_three_concurrent_calls(monkeypatch):
    active_calls = 0
    max_active_calls = 0
    total_calls = 0

    async def fake_groq(chunk, user_id):
        nonlocal active_calls, max_active_calls, total_calls

        active_calls += 1
        total_calls += 1
        max_active_calls = max(max_active_calls, active_calls)

        try:
            await asyncio.sleep(0.05)
            return [], [], True
        finally:
            active_calls -= 1

    mock_groq_configuration(monkeypatch)

    monkeypatch.setattr(
        extractor,
        "_groq_extract_from_chunk",
        fake_groq,
    )

    monkeypatch.setattr(
        extractor,
        "_local_extract_from_chunk",
        lambda chunk: ([], []),
    )

    chunks = [
        {"id": str(i), "text": f"Test chunk {i}"}
        for i in range(8)
    ]

    result = await extractor.extract_and_persist_graph_data(
        FakeDB(),
        "test-user",
        "test-document",
        "test.txt",
        chunks,
    )

    assert total_calls == 8
    assert max_active_calls == 3
    assert result[2] == "groq/test-model"


@pytest.mark.asyncio
async def test_groq_failure_uses_local_fallback(monkeypatch):
    local_calls = []

    async def fake_groq(chunk, user_id):
        if chunk["id"] == "0":
            raise RuntimeError("Simulated Groq failure")

        return [], [], True

    def fake_local(chunk):
        local_calls.append(chunk["id"])
        return [], []

    mock_groq_configuration(monkeypatch)

    monkeypatch.setattr(
        extractor,
        "_groq_extract_from_chunk",
        fake_groq,
    )

    monkeypatch.setattr(
        extractor,
        "_local_extract_from_chunk",
        fake_local,
    )

    chunks = [
        {"id": str(i), "text": f"Test chunk {i}"}
        for i in range(3)
    ]

    result = await extractor.extract_and_persist_graph_data(
        FakeDB(),
        "test-user",
        "test-document",
        "test.txt",
        chunks,
    )

    assert "0" in local_calls
    assert result[2] == "groq/test-model"
