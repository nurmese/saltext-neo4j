# pylint: disable=unused-argument  # parametrized fixtures are requested to apply their value

from unittest.mock import MagicMock

import pytest
from salt.exceptions import CommandExecutionError

import saltext.neo4j.states.neo4j_mod as neo4j_state


@pytest.fixture
def salt_funcs():
    funcs = {
        "neo4j.ping": MagicMock(return_value=True),
        "neo4j.constraint_get": MagicMock(return_value=None),
        "neo4j.constraint_create": MagicMock(return_value=True),
        "neo4j.constraint_drop": MagicMock(return_value=True),
        "neo4j.index_get": MagicMock(return_value=None),
        "neo4j.index_create": MagicMock(return_value=True),
        "neo4j.index_drop": MagicMock(return_value=True),
    }
    return funcs


@pytest.fixture
def test_mode():
    return False


@pytest.fixture
def configure_loader_modules(salt_funcs, test_mode):
    return {neo4j_state: {"__salt__": salt_funcs, "__opts__": {"test": test_mode}}}


CONSTRAINT = {
    "name": "c",
    "type": "unique",
    "entity": "node",
    "labels": ["Person"],
    "properties": ["email"],
}
INDEX = {
    "name": "i",
    "type": "range",
    "entity": "node",
    "labels": ["Person"],
    "properties": ["name"],
    "state": "ONLINE",
    "constraint": None,
}
DESIRED_CONSTRAINT = {
    "type": "unique",
    "entity": "node",
    "labels": ["Person"],
    "properties": ["email"],
}


def test_virtual_without_execution_module(salt_funcs):
    del salt_funcs["neo4j.ping"]
    ret = neo4j_state.__virtual__()
    assert ret[0] is False
    assert "execution module" in ret[1]


def test_virtual_with_execution_module():
    assert neo4j_state.__virtual__() == "neo4j"


def test_constraint_present_creates(salt_funcs):
    ret = neo4j_state.constraint_present("c", "Person", "email", uri="bolt://x:7687")
    assert ret["result"] is True
    assert ret["changes"] == {"new": DESIRED_CONSTRAINT}
    salt_funcs["neo4j.constraint_create"].assert_called_once_with(
        "c",
        "Person",
        ["email"],
        type="unique",
        entity="node",
        profile=None,
        uri="bolt://x:7687",
        user=None,
        password=None,
        database=None,
    )


@pytest.mark.parametrize("test_mode", (True,))
def test_constraint_present_test_mode(salt_funcs, test_mode):
    ret = neo4j_state.constraint_present("c", "Person", "email")
    assert ret["result"] is None
    assert "would be created" in ret["comment"]
    assert ret["changes"] == {"new": DESIRED_CONSTRAINT}
    salt_funcs["neo4j.constraint_create"].assert_not_called()


def test_constraint_present_already_present(salt_funcs):
    salt_funcs["neo4j.constraint_get"].return_value = CONSTRAINT
    ret = neo4j_state.constraint_present("c", "Person", ["email"])
    assert ret["result"] is True
    assert not ret["changes"]
    assert "already present" in ret["comment"]
    salt_funcs["neo4j.constraint_create"].assert_not_called()


def test_constraint_present_different_definition(salt_funcs):
    salt_funcs["neo4j.constraint_get"].return_value = CONSTRAINT
    ret = neo4j_state.constraint_present("c", "Person", "other")
    assert ret["result"] is False
    assert "different definition" in ret["comment"]
    assert "other" in ret["comment"]
    salt_funcs["neo4j.constraint_create"].assert_not_called()
    salt_funcs["neo4j.constraint_drop"].assert_not_called()


def test_constraint_present_error(salt_funcs):
    salt_funcs["neo4j.constraint_create"].side_effect = CommandExecutionError("boom")
    ret = neo4j_state.constraint_present("c", "Person", "email")
    assert ret["result"] is False
    assert ret["comment"] == "boom"
    assert not ret["changes"]


def test_constraint_absent_drops(salt_funcs):
    salt_funcs["neo4j.constraint_get"].return_value = CONSTRAINT
    ret = neo4j_state.constraint_absent("c")
    assert ret["result"] is True
    assert ret["changes"] == {"old": CONSTRAINT}
    salt_funcs["neo4j.constraint_drop"].assert_called_once()


def test_constraint_absent_already_absent(salt_funcs):
    ret = neo4j_state.constraint_absent("c")
    assert ret["result"] is True
    assert not ret["changes"]
    salt_funcs["neo4j.constraint_drop"].assert_not_called()


@pytest.mark.parametrize("test_mode", (True,))
def test_constraint_absent_test_mode(salt_funcs, test_mode):
    salt_funcs["neo4j.constraint_get"].return_value = CONSTRAINT
    ret = neo4j_state.constraint_absent("c")
    assert ret["result"] is None
    assert ret["changes"] == {"old": CONSTRAINT}
    salt_funcs["neo4j.constraint_drop"].assert_not_called()


def test_constraint_absent_error(salt_funcs):
    salt_funcs["neo4j.constraint_get"].side_effect = CommandExecutionError("down")
    ret = neo4j_state.constraint_absent("c")
    assert ret["result"] is False
    assert ret["comment"] == "down"


def test_index_present_creates(salt_funcs):
    ret = neo4j_state.index_present("i", "Person", "name", type="text")
    assert ret["result"] is True
    assert ret["changes"]["new"]["type"] == "text"
    assert salt_funcs["neo4j.index_create"].call_args.kwargs["type"] == "text"


def test_index_present_already_present_ignores_server_only_fields(salt_funcs):
    salt_funcs["neo4j.index_get"].return_value = INDEX
    ret = neo4j_state.index_present("i", "Person", ["name"])
    assert ret["result"] is True
    assert "already present" in ret["comment"]
    salt_funcs["neo4j.index_create"].assert_not_called()


def test_index_present_different_type(salt_funcs):
    salt_funcs["neo4j.index_get"].return_value = INDEX
    ret = neo4j_state.index_present("i", "Person", "name", type="text")
    assert ret["result"] is False
    assert "different definition" in ret["comment"]


def test_index_absent(salt_funcs):
    salt_funcs["neo4j.index_get"].return_value = INDEX
    ret = neo4j_state.index_absent("i", profile="prod")
    assert ret["result"] is True
    assert ret["changes"] == {"old": INDEX}
    assert salt_funcs["neo4j.index_drop"].call_args.kwargs["profile"] == "prod"
