import pytest

pytestmark = [
    pytest.mark.requires_salt_modules("neo4j.ping", "neo4j.query"),
]


def test_ping(salt_call_cli):
    ret = salt_call_cli.run("neo4j.ping")
    assert ret.returncode == 0
    assert ret.data is True


def test_ping_wrong_password(salt_call_cli):
    ret = salt_call_cli.run("neo4j.ping", "password=wrong")
    assert ret.returncode == 0
    assert ret.data is False


def test_query(salt_call_cli):
    ret = salt_call_cli.run("neo4j.query", "RETURN $n AS n", 'params={"n": 1}')
    assert ret.returncode == 0
    assert ret.data == [{"n": 1}]


def test_query_syntax_error(salt_call_cli):
    ret = salt_call_cli.run("neo4j.query", "RETURN")
    assert ret.returncode != 0
    assert "Neo4j query failed" in ret.stderr


def test_constraint_roundtrip(salt_call_cli):
    try:
        assert salt_call_cli.run("neo4j.constraint_create", "it_unique", "ItPerson", "email").data
        assert salt_call_cli.run("neo4j.constraint_get", "it_unique").data["type"] == "unique"
    finally:
        salt_call_cli.run("neo4j.constraint_drop", "it_unique")
