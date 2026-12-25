# pylint: disable=unused-argument  # fixtures are requested to apply their side effects

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from neo4j import RoutingControl
from neo4j.exceptions import AuthError
from neo4j.exceptions import Neo4jError
from neo4j.exceptions import ServiceUnavailable
from salt.exceptions import CommandExecutionError
from salt.exceptions import SaltInvocationError

import saltext.neo4j.modules.neo4j_mod as neo4j_module


@pytest.fixture
def config():
    return {}


@pytest.fixture
def configure_loader_modules(config):
    def config_option(key, default=None):
        return config.get(key, default)

    return {
        neo4j_module: {
            "__salt__": {"config.option": config_option},
        },
    }


@pytest.fixture
def driver():
    mock = MagicMock()
    mock.execute_query.return_value = ([], MagicMock(), [])
    with patch.object(neo4j_module.GraphDatabase, "driver", return_value=mock) as factory:
        mock.factory = factory
        yield mock


def _record(data):
    rec = MagicMock()
    rec.data.return_value = data
    return rec


def test_virtual_without_driver():
    with patch.object(neo4j_module, "HAS_NEO4J", False):
        ret = neo4j_module.__virtual__()
    assert ret[0] is False
    assert "neo4j" in ret[1]


def test_virtual_with_driver():
    assert neo4j_module.__virtual__() == "neo4j"


def test_get_config_defaults():
    assert neo4j_module._get_config() == {
        "uri": "bolt://localhost:7687",
        "user": "neo4j",
        "password": None,
        "database": None,
    }


@pytest.mark.parametrize("config", ({"neo4j": {"uri": "bolt://db:7687", "password": "pw"}},))
def test_get_config_from_config(config):
    ret = neo4j_module._get_config()
    assert ret["uri"] == "bolt://db:7687"
    assert ret["password"] == "pw"
    assert ret["user"] == "neo4j"


@pytest.mark.parametrize("config", ({"neo4j": {"uri": "bolt://db:7687", "password": "pw"}},))
def test_get_config_overrides_win(config):
    ret = neo4j_module._get_config(uri="bolt://other:7687", database="graph")
    assert ret["uri"] == "bolt://other:7687"
    assert ret["database"] == "graph"
    assert ret["password"] == "pw"


@pytest.mark.parametrize(
    "config",
    (
        {
            "neo4j": {"uri": "bolt://db:7687"},
            "prod": {"uri": "neo4j+s://prod:7687", "user": "salt", "unknown": "ignored"},
        },
    ),
)
def test_get_config_profile(config):
    ret = neo4j_module._get_config(profile="prod")
    assert ret["uri"] == "neo4j+s://prod:7687"
    assert ret["user"] == "salt"
    assert "unknown" not in ret


def test_get_config_missing_profile():
    with pytest.raises(SaltInvocationError, match="profile named 'missing'"):
        neo4j_module._get_config(profile="missing")


@pytest.mark.parametrize("config", ({"neo4j": "not-a-dict"},))
def test_get_config_invalid_type(config):
    with pytest.raises(SaltInvocationError, match="must be a dictionary"):
        neo4j_module._get_config()


def test_connect_without_password_uses_no_auth(driver):
    with neo4j_module._connect():
        pass
    driver.factory.assert_called_once_with("bolt://localhost:7687", auth=None)


@pytest.mark.parametrize("config", ({"neo4j": {"user": "salt", "password": "pw"}},))
def test_connect_with_password_uses_auth(driver, config):
    with neo4j_module._connect():
        pass
    driver.factory.assert_called_once_with("bolt://localhost:7687", auth=("salt", "pw"))


def test_connect_closes_driver_on_error(driver):
    with pytest.raises(RuntimeError):
        with neo4j_module._connect():
            raise RuntimeError("boom")
    driver.close.assert_called_once()


def test_connect_invalid_uri():
    with pytest.raises(CommandExecutionError, match="Failed to create Neo4j driver"):
        with neo4j_module._connect(uri="notascheme://x"):
            pass


def test_ping_success(driver):
    assert neo4j_module.ping() is True
    driver.verify_connectivity.assert_called_once_with()
    driver.close.assert_called_once()


@pytest.mark.parametrize("exc", (ServiceUnavailable("down"), AuthError("bad creds"), OSError("x")))
def test_ping_failure(driver, exc):
    driver.verify_connectivity.side_effect = exc
    assert neo4j_module.ping() is False
    driver.close.assert_called_once()


def test_query_returns_records(driver):
    driver.execute_query.return_value = (
        [_record({"name": "Alice"}), _record({"name": "Bob"})],
        MagicMock(),
        ["name"],
    )
    ret = neo4j_module.query("MATCH (n) RETURN n.name AS name", database="graph")
    assert ret == [{"name": "Alice"}, {"name": "Bob"}]
    driver.execute_query.assert_called_once_with(
        "MATCH (n) RETURN n.name AS name",
        parameters_=None,
        database_="graph",
        routing_=RoutingControl.WRITE,
    )
    driver.close.assert_called_once()


def test_query_passes_params_and_read_only(driver):
    neo4j_module.query("MATCH (n {name: $name}) RETURN n", params={"name": "Alice"}, read_only=True)
    driver.execute_query.assert_called_once_with(
        "MATCH (n {name: $name}) RETURN n",
        parameters_={"name": "Alice"},
        database_=None,
        routing_=RoutingControl.READ,
    )


def test_query_converts_unserializable_values(driver):
    date = MagicMock()
    date.iso_format.return_value = "2026-01-02"
    driver.execute_query.return_value = (
        [_record({"d": date, "nested": {"l": [date, 1]}, "other": object})],
        MagicMock(),
        [],
    )
    ret = neo4j_module.query("RETURN 1")
    assert ret == [{"d": "2026-01-02", "nested": {"l": ["2026-01-02", 1]}, "other": str(object)}]


@pytest.mark.parametrize("cypher", (None, "", 5))
def test_query_requires_cypher(driver, cypher):
    with pytest.raises(SaltInvocationError, match="Cypher query"):
        neo4j_module.query(cypher)
    driver.factory.assert_not_called()


def test_query_params_must_be_dict(driver):
    with pytest.raises(SaltInvocationError, match="'params' must be a dictionary"):
        neo4j_module.query("RETURN 1", params=["a"])


def test_query_wraps_driver_errors(driver):
    driver.execute_query.side_effect = ServiceUnavailable("down")
    with pytest.raises(CommandExecutionError, match="Neo4j query failed: down"):
        neo4j_module.query("RETURN 1")
    driver.close.assert_called_once()


def _cypher(driver):
    return driver.execute_query.call_args.args[0]


def test_query_error_uses_code_and_message(driver):
    class SyntaxProblem(Neo4jError):
        code = "Neo.ClientError.Statement.SyntaxError"
        message = "Invalid input ''"

    driver.execute_query.side_effect = SyntaxProblem()
    with pytest.raises(CommandExecutionError) as exc:
        neo4j_module.query("RETURN")
    assert str(exc.value) == (
        "Neo4j query failed: Neo.ClientError.Statement.SyntaxError: Invalid input ''"
    )


@pytest.mark.parametrize(
    "identifier,expected",
    (("Person", "`Person`"), ("we`ird", "`we``ird`"), ("a b", "`a b`")),
)
def test_quote(identifier, expected):
    assert neo4j_module._quote(identifier, "x") == expected


@pytest.mark.parametrize("identifier", (None, "", 5, "a\x00b"))
def test_quote_invalid(identifier):
    with pytest.raises(SaltInvocationError, match="'x' must be a non-empty string"):
        neo4j_module._quote(identifier, "x")


@pytest.mark.parametrize(
    "kwargs,expected",
    (
        (
            {},
            "CREATE CONSTRAINT `c` IF NOT EXISTS FOR (e:`Person`) REQUIRE (e.`email`) IS UNIQUE",
        ),
        (
            {"properties": ["a", "b"], "type": "key"},
            "CREATE CONSTRAINT `c` IF NOT EXISTS FOR (e:`Person`) "
            "REQUIRE (e.`a`, e.`b`) IS NODE KEY",
        ),
        (
            {"type": "not_null"},
            "CREATE CONSTRAINT `c` IF NOT EXISTS FOR (e:`Person`) REQUIRE e.`email` IS NOT NULL",
        ),
        (
            {"entity": "relationship", "label": "KNOWS", "properties": "since"},
            "CREATE CONSTRAINT `c` IF NOT EXISTS FOR ()-[e:`KNOWS`]-() "
            "REQUIRE (e.`since`) IS UNIQUE",
        ),
        (
            {"entity": "relationship", "label": "KNOWS", "properties": "since", "type": "key"},
            "CREATE CONSTRAINT `c` IF NOT EXISTS FOR ()-[e:`KNOWS`]-() "
            "REQUIRE (e.`since`) IS RELATIONSHIP KEY",
        ),
    ),
)
def test_constraint_create(driver, kwargs, expected):
    args = {"name": "c", "label": "Person", "properties": "email"}
    args.update(kwargs)
    assert neo4j_module.constraint_create(**args) is True
    assert _cypher(driver) == expected
    driver.close.assert_called_once()


def test_constraint_create_escapes_identifiers(driver):
    neo4j_module.constraint_create("c`; DROP", "La`bel", "pro`p")
    assert _cypher(driver) == (
        "CREATE CONSTRAINT `c``; DROP` IF NOT EXISTS FOR (e:`La``bel`) "
        "REQUIRE (e.`pro``p`) IS UNIQUE"
    )


@pytest.mark.parametrize(
    "kwargs,match",
    (
        ({"type": "bogus"}, "'type' must be one of"),
        ({"entity": "graph"}, "'entity' must be either"),
        ({"properties": []}, "'properties' must be"),
        ({"properties": ["a", "b"], "type": "not_null"}, "exactly one property"),
        ({"label": ""}, "'label' must be"),
    ),
)
def test_constraint_create_invalid(driver, kwargs, match):
    args = {"name": "c", "label": "Person", "properties": "email"}
    args.update(kwargs)
    with pytest.raises(SaltInvocationError, match=match):
        neo4j_module.constraint_create(**args)
    driver.execute_query.assert_not_called()


def test_constraint_drop(driver):
    assert neo4j_module.constraint_drop("c") is True
    assert _cypher(driver) == "DROP CONSTRAINT `c` IF EXISTS"


def test_constraint_list_normalizes(driver):
    driver.execute_query.return_value = (
        [
            _record(
                {
                    "name": "u",
                    "type": "UNIQUENESS",
                    "entityType": "NODE",
                    "labelsOrTypes": ["Person"],
                    "properties": ["email"],
                }
            ),
            _record(
                {
                    "name": "k",
                    "type": "RELATIONSHIP_KEY",
                    "entityType": "RELATIONSHIP",
                    "labelsOrTypes": ["KNOWS"],
                    "properties": ["since"],
                }
            ),
        ],
        MagicMock(),
        [],
    )
    assert neo4j_module.constraint_list() == [
        {
            "name": "u",
            "type": "unique",
            "entity": "node",
            "labels": ["Person"],
            "properties": ["email"],
        },
        {
            "name": "k",
            "type": "key",
            "entity": "relationship",
            "labels": ["KNOWS"],
            "properties": ["since"],
        },
    ]
    assert driver.execute_query.call_args.kwargs["routing_"] == RoutingControl.READ


def test_constraint_get_and_exists(driver):
    driver.execute_query.return_value = ([], MagicMock(), [])
    assert neo4j_module.constraint_get("c") is None
    assert neo4j_module.constraint_exists("c") is False
    assert driver.execute_query.call_args.kwargs["parameters_"] == {"name": "c"}
    assert "WHERE name = $name" in _cypher(driver)

    driver.execute_query.return_value = (
        [
            _record(
                {
                    "name": "c",
                    "type": "NODE_PROPERTY_EXISTENCE",
                    "entityType": "NODE",
                    "labelsOrTypes": ["P"],
                    "properties": ["x"],
                }
            )
        ],
        MagicMock(),
        [],
    )
    assert neo4j_module.constraint_get("c")["type"] == "not_null"
    assert neo4j_module.constraint_exists("c") is True


@pytest.mark.parametrize("func", ("constraint_get", "index_get"))
def test_get_requires_name(driver, func):
    with pytest.raises(SaltInvocationError, match="name is required"):
        getattr(neo4j_module, func)("")


@pytest.mark.parametrize(
    "kwargs,expected",
    (
        ({}, "CREATE RANGE INDEX `i` IF NOT EXISTS FOR (e:`Person`) ON (e.`name`)"),
        (
            {"properties": ["a", "b"]},
            "CREATE RANGE INDEX `i` IF NOT EXISTS FOR (e:`Person`) ON (e.`a`, e.`b`)",
        ),
        ({"type": "text"}, "CREATE TEXT INDEX `i` IF NOT EXISTS FOR (e:`Person`) ON (e.`name`)"),
        (
            {"type": "point", "entity": "relationship", "label": "LIVES"},
            "CREATE POINT INDEX `i` IF NOT EXISTS FOR ()-[e:`LIVES`]-() ON (e.`name`)",
        ),
    ),
)
def test_index_create(driver, kwargs, expected):
    args = {"name": "i", "label": "Person", "properties": "name"}
    args.update(kwargs)
    assert neo4j_module.index_create(**args) is True
    assert _cypher(driver) == expected


@pytest.mark.parametrize(
    "kwargs,match",
    (
        ({"type": "fulltext"}, "'type' must be one of"),
        ({"type": "text", "properties": ["a", "b"]}, "exactly one property"),
        ({"properties": None}, "'properties' must be"),
    ),
)
def test_index_create_invalid(driver, kwargs, match):
    args = {"name": "i", "label": "Person", "properties": "name"}
    args.update(kwargs)
    with pytest.raises(SaltInvocationError, match=match):
        neo4j_module.index_create(**args)
    driver.execute_query.assert_not_called()


def test_index_drop(driver):
    assert neo4j_module.index_drop("i") is True
    assert _cypher(driver) == "DROP INDEX `i` IF EXISTS"


def test_index_list_normalizes(driver):
    driver.execute_query.return_value = (
        [
            _record(
                {
                    "name": "i",
                    "type": "RANGE",
                    "entityType": "NODE",
                    "labelsOrTypes": ["Person"],
                    "properties": ["name"],
                    "state": "ONLINE",
                    "owningConstraint": None,
                }
            )
        ],
        MagicMock(),
        [],
    )
    assert neo4j_module.index_list() == [
        {
            "name": "i",
            "type": "range",
            "entity": "node",
            "labels": ["Person"],
            "properties": ["name"],
            "state": "ONLINE",
            "constraint": None,
        }
    ]
    assert neo4j_module.index_exists("i") is True


def test_schema_functions_forward_connection_args(driver):
    neo4j_module.constraint_drop("c", uri="bolt://other:7687", database="graph")
    driver.factory.assert_called_once_with("bolt://other:7687", auth=None)
    assert driver.execute_query.call_args.kwargs["database_"] == "graph"
