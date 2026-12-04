import pytest
from harness.models.client import MockClient

@pytest.mark.asyncio
async def test_mock_deterministic():
    c = MockClient()
    m = [{"role": "user", "content": "hello world"}]
    a = await c.generate(m, model="mock-medium")
    b = await c.generate(m, model="mock-medium")
    assert a == b
