import pytest

from tests.conftest import NEO4J_PASSWORD
from tests.conftest import NEO4J_USER

pytestmark = [
    pytest.mark.requires_salt_states(
        "neo4j.constraint_present",
        "neo4j.constraint_absent",
        "neo4j.index_present",
        "neo4j.index_absent",
    ),
]


@pytest.fixture(scope="module")
def minion_config_overrides(neo4j_container):
    return {
        "neo4j": {"uri": neo4j_container, "user": NEO4J_USER, "password": NEO4J_PASSWORD},
    }


@pytest.fixture
def neo4j(states):
    return states.neo4j


@pytest.fixture(autouse=True)
def cleanup(modules):
    yield
    modules.neo4j.constraint_drop("st_unique")
    modules.neo4j.index_drop("st_index")


def test_constraint_present_and_absent(neo4j):
    ret = neo4j.constraint_present(name="st_unique", label="Person", properties="email")
    assert ret.result is True
    assert ret.changes["new"]["labels"] == ["Person"]

    ret = neo4j.constraint_present(name="st_unique", label="Person", properties="email")
    assert ret.result is True
    assert not ret.changes
    assert "already present" in ret.comment

    ret = neo4j.constraint_absent(name="st_unique")
    assert ret.result is True
    assert ret.changes["old"]["name"] == "st_unique"

    ret = neo4j.constraint_absent(name="st_unique")
    assert ret.result is True
    assert not ret.changes


def test_constraint_present_test_mode(neo4j, modules):
    ret = neo4j.constraint_present(name="st_unique", label="Person", properties="email", test=True)
    assert ret.result is None
    assert modules.neo4j.constraint_exists("st_unique") is False


def test_constraint_present_different_definition_fails(neo4j):
    neo4j.constraint_present(name="st_unique", label="Person", properties="email")
    ret = neo4j.constraint_present(name="st_unique", label="Person", properties="other")
    assert ret.result is False
    assert "different definition" in ret.comment


def test_index_present_and_absent(neo4j):
    ret = neo4j.index_present(name="st_index", label="Person", properties="name")
    assert ret.result is True
    assert ret.changes["new"]["type"] == "range"

    assert not neo4j.index_present(name="st_index", label="Person", properties="name").changes

    ret = neo4j.index_present(name="st_index", label="Person", properties="name", type="text")
    assert ret.result is False

    ret = neo4j.index_absent(name="st_index")
    assert ret.result is True
    assert ret.changes["old"]["name"] == "st_index"
