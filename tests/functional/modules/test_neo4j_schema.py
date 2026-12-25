import pytest

from tests.conftest import NEO4J_PASSWORD
from tests.conftest import NEO4J_USER

pytestmark = [
    pytest.mark.requires_salt_modules("neo4j.query", "neo4j.constraint_create"),
]


@pytest.fixture(scope="module")
def minion_config_overrides(neo4j_container):
    return {
        "neo4j": {"uri": neo4j_container, "user": NEO4J_USER, "password": NEO4J_PASSWORD},
    }


@pytest.fixture
def neo4j(modules):
    return modules.neo4j


@pytest.fixture
def cleanup(neo4j):
    yield
    neo4j.constraint_drop("fn_unique")
    neo4j.index_drop("fn_index")
    neo4j.query("MATCH (p:FnPerson) DELETE p")


def test_ping_and_query(neo4j):
    assert neo4j.ping() is True
    assert neo4j.ping(password="wrong") is False
    assert neo4j.query("RETURN 1 AS x") == [{"x": 1}]


@pytest.mark.usefixtures("cleanup")
def test_query_params_and_read_only(neo4j):
    created = neo4j.query("CREATE (p:FnPerson {name: $name}) RETURN p.name AS name", {"name": "A"})
    assert created == [{"name": "A"}]
    found = neo4j.query("MATCH (p:FnPerson) RETURN p.name AS name", read_only=True)
    assert found == [{"name": "A"}]


def test_query_serializes_dates(neo4j):
    assert neo4j.query("RETURN date('2026-01-02') AS d") == [{"d": "2026-01-02"}]


def test_query_syntax_error(neo4j):
    with pytest.raises(
        Exception, match="Neo4j query failed: Neo.ClientError.Statement.SyntaxError"
    ):
        neo4j.query("RETURN")


@pytest.mark.usefixtures("cleanup")
def test_constraint_lifecycle(neo4j):
    assert neo4j.constraint_exists("fn_unique") is False
    assert neo4j.constraint_create("fn_unique", "FnPerson", "email") is True
    # Creating it again is a no-op
    assert neo4j.constraint_create("fn_unique", "FnPerson", "email") is True

    assert neo4j.constraint_exists("fn_unique") is True
    assert neo4j.constraint_get("fn_unique") == {
        "name": "fn_unique",
        "type": "unique",
        "entity": "node",
        "labels": ["FnPerson"],
        "properties": ["email"],
    }
    assert "fn_unique" in [c["name"] for c in neo4j.constraint_list()]

    assert neo4j.constraint_drop("fn_unique") is True
    assert neo4j.constraint_get("fn_unique") is None


@pytest.mark.usefixtures("cleanup")
def test_unique_constraint_is_enforced(neo4j):
    neo4j.constraint_create("fn_unique", "FnPerson", "email")
    create = "CREATE (:FnPerson {email: $email})"
    neo4j.query(create, {"email": "a@example.com"})
    with pytest.raises(Exception, match="already exists"):
        neo4j.query(create, {"email": "a@example.com"})


@pytest.mark.usefixtures("cleanup")
def test_index_lifecycle(neo4j):
    assert neo4j.index_exists("fn_index") is False
    assert neo4j.index_create("fn_index", "FnPerson", "name") is True

    index = neo4j.index_get("fn_index")
    assert index["type"] == "range"
    assert index["entity"] == "node"
    assert index["labels"] == ["FnPerson"]
    assert index["properties"] == ["name"]
    assert index["constraint"] is None
    assert "fn_index" in [i["name"] for i in neo4j.index_list()]

    assert neo4j.index_drop("fn_index") is True
    assert neo4j.index_exists("fn_index") is False


@pytest.mark.usefixtures("cleanup")
def test_text_index(neo4j):
    neo4j.index_create("fn_index", "FnPerson", "bio", type="text")
    assert neo4j.index_get("fn_index")["type"] == "text"


def test_identifiers_are_escaped(neo4j):
    name = "weird`name"
    assert neo4j.index_create(name, "Odd`Label", "odd`prop") is True
    try:
        index = neo4j.index_get(name)
        assert index["labels"] == ["Odd`Label"]
        assert index["properties"] == ["odd`prop"]
    finally:
        neo4j.index_drop(name)
