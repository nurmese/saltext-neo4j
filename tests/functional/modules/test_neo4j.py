import pytest

pytestmark = [
    pytest.mark.requires_salt_modules("neo4j.example_function"),
]


@pytest.fixture
def neo4j(modules):
    return modules.neo4j


def test_replace_this_this_with_something_meaningful(neo4j):
    echo_str = "Echoed!"
    res = neo4j.example_function(echo_str)
    assert res == echo_str
