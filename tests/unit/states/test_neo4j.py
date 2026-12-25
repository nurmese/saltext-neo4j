import pytest

import saltext.neo4j.states.neo4j_mod as neo4j_state


@pytest.fixture
def configure_loader_modules():
    return {neo4j_state: {"__salt__": {}}}


def test_virtual_without_execution_module():
    ret = neo4j_state.__virtual__()
    assert ret[0] is False
    assert "execution module" in ret[1]


def test_virtual_with_execution_module():
    neo4j_state.__salt__["neo4j.ping"] = lambda: True
    assert neo4j_state.__virtual__() == "neo4j"
