import pytest

pytestmark = [
    pytest.mark.requires_salt_modules("neo4j.ping", "neo4j.query"),
]


@pytest.fixture
def neo4j(modules):
    return modules.neo4j


def test_ping_unreachable_server(neo4j):
    # Nothing listens on port 1, so the connection is refused immediately.
    assert neo4j.ping(uri="bolt://127.0.0.1:1") is False
