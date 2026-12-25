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


@pytest.fixture
def cleanup(salt_call):
    yield
    salt_call("neo4j.constraint_drop", "it_unique")
    salt_call("neo4j.index_drop", "it_index")
    salt_call("neo4j.query", "MATCH (p:ItPerson) DELETE p")


@pytest.mark.usefixtures("cleanup")
def test_constraint_lifecycle(salt_call):
    assert salt_call("neo4j.constraint_exists", "it_unique").data is False
    assert salt_call("neo4j.constraint_create", "it_unique", "ItPerson", "email").data is True
    # Creating it again is a no-op
    assert salt_call("neo4j.constraint_create", "it_unique", "ItPerson", "email").data is True

    assert salt_call("neo4j.constraint_exists", "it_unique").data is True
    assert salt_call("neo4j.constraint_get", "it_unique").data == {
        "name": "it_unique",
        "type": "unique",
        "entity": "node",
        "labels": ["ItPerson"],
        "properties": ["email"],
    }
    assert "it_unique" in [c["name"] for c in salt_call("neo4j.constraint_list").data]

    assert salt_call("neo4j.constraint_drop", "it_unique").data is True
    assert salt_call("neo4j.constraint_get", "it_unique").data is None


@pytest.mark.usefixtures("cleanup")
def test_unique_constraint_is_enforced(salt_call):
    salt_call("neo4j.constraint_create", "it_unique", "ItPerson", "email")
    create = "CREATE (:ItPerson {email: $email})"
    assert salt_call("neo4j.query", create, 'params={"email": "a@example.com"}').returncode == 0
    ret = salt_call("neo4j.query", create, 'params={"email": "a@example.com"}')
    assert ret.returncode != 0
    assert "already exists" in ret.stderr


@pytest.mark.usefixtures("cleanup")
def test_index_lifecycle(salt_call):
    assert salt_call("neo4j.index_exists", "it_index").data is False
    assert salt_call("neo4j.index_create", "it_index", "ItPerson", "name").data is True

    index = salt_call("neo4j.index_get", "it_index").data
    assert index["type"] == "range"
    assert index["entity"] == "node"
    assert index["labels"] == ["ItPerson"]
    assert index["properties"] == ["name"]
    assert index["constraint"] is None
    assert "it_index" in [i["name"] for i in salt_call("neo4j.index_list").data]

    assert salt_call("neo4j.index_drop", "it_index").data is True
    assert salt_call("neo4j.index_exists", "it_index").data is False


@pytest.mark.usefixtures("cleanup")
def test_text_index(salt_call):
    salt_call("neo4j.index_create", "it_index", "ItPerson", "bio", "type=text")
    assert salt_call("neo4j.index_get", "it_index").data["type"] == "text"


def test_identifiers_are_escaped(salt_call):
    name = "weird`name"
    assert salt_call("neo4j.index_create", name, "Odd`Label", "odd`prop").data is True
    try:
        index = salt_call("neo4j.index_get", name).data
        assert index["labels"] == ["Odd`Label"]
        assert index["properties"] == ["odd`prop"]
    finally:
        salt_call("neo4j.index_drop", name)
