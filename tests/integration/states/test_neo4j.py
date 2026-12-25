import pytest

pytestmark = [
    pytest.mark.requires_salt_states("neo4j.constraint_present", "neo4j.constraint_absent"),
]


def test_constraint_present_and_absent(salt_call_cli):
    try:
        ret = salt_call_cli.run(
            "state.single",
            "neo4j.constraint_present",
            "name=it_state_unique",
            "label=Person",
            "properties=email",
        )
        assert ret.returncode == 0, ret.stderr
        (result,) = ret.data.values()
        assert result["result"] is True
        assert result["changes"]["new"]["labels"] == ["Person"]
    finally:
        ret = salt_call_cli.run("state.single", "neo4j.constraint_absent", "name=it_state_unique")
    (result,) = ret.data.values()
    assert result["result"] is True
    assert result["changes"]["old"]["name"] == "it_state_unique"
