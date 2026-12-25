import pytest

pytestmark = [
    pytest.mark.requires_salt_modules("neo4j.ping", "neo4j.query"),
]


@pytest.fixture
def salt_call(salt_call_cli):
    def _run(*args, **kwargs):
        return salt_call_cli.run(*args, **kwargs)

    return _run


def test_ping(salt_call):
    ret = salt_call("neo4j.ping")
    assert ret.returncode == 0
    assert ret.data is True


def test_ping_wrong_password(salt_call):
    ret = salt_call("neo4j.ping", "password=wrong")
    assert ret.returncode == 0
    assert ret.data is False


def test_query(salt_call):
    ret = salt_call("neo4j.query", "RETURN 1 AS x")
    assert ret.returncode == 0
    assert ret.data == [{"x": 1}]


def test_query_params_and_roundtrip(salt_call):
    ret = salt_call(
        "neo4j.query",
        "CREATE (p:SaltTest {name: $name}) RETURN p.name AS name",
        'params={"name": "Alice"}',
    )
    assert ret.returncode == 0
    assert ret.data == [{"name": "Alice"}]

    ret = salt_call(
        "neo4j.query",
        "MATCH (p:SaltTest) RETURN p.name AS name",
        "read_only=True",
    )
    assert ret.data == [{"name": "Alice"}]

    salt_call("neo4j.query", "MATCH (p:SaltTest) DELETE p")


def test_query_serializes_dates(salt_call):
    ret = salt_call("neo4j.query", "RETURN date('2026-01-02') AS d")
    assert ret.data == [{"d": "2026-01-02"}]


def test_query_syntax_error(salt_call):
    ret = salt_call("neo4j.query", "RETURN")
    assert ret.returncode != 0
    assert "Neo4j query failed" in ret.stderr
