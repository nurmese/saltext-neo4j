import pytest

pytestmark = [
    pytest.mark.requires_salt_states("neo4j.exampled"),
]


@pytest.fixture
def neo4j(states):
    return states.neo4j


def test_replace_this_this_with_something_meaningful(neo4j):
    echo_str = "Echoed!"
    ret = neo4j.exampled(echo_str)
    assert ret.result
    assert not ret.changes
    assert echo_str in ret.comment
