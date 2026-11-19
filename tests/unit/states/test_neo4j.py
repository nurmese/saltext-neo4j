import pytest
import salt.modules.test as testmod

import saltext.neo4j.modules.neo4j_mod as neo4j_module
import saltext.neo4j.states.neo4j_mod as neo4j_state


@pytest.fixture
def configure_loader_modules():
    return {
        neo4j_module: {
            "__salt__": {
                "test.echo": testmod.echo,
            },
        },
        neo4j_state: {
            "__salt__": {
                "neo4j.example_function": neo4j_module.example_function,
            },
        },
    }


def test_replace_this_this_with_something_meaningful():
    echo_str = "Echoed!"
    expected = {
        "name": echo_str,
        "changes": {},
        "result": True,
        "comment": f"The 'neo4j.example_function' returned: '{echo_str}'",
    }
    assert neo4j_state.exampled(echo_str) == expected
