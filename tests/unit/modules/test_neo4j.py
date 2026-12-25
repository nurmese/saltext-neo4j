# pylint: disable=unused-argument  # fixtures are requested to apply their side effects

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from neo4j import RoutingControl
from neo4j.exceptions import AuthError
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
