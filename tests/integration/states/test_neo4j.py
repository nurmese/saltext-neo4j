import pytest

pytestmark = [
    pytest.mark.requires_salt_states(
        "neo4j.constraint_present",
        "neo4j.constraint_absent",
        "neo4j.index_present",
        "neo4j.index_absent",
    ),
]


@pytest.fixture
def state(salt_call_cli):
    def _run(function, *args, **kwargs):
        ret = salt_call_cli.run(
            "state.single",
            f"neo4j.{function}",
            *args,
            *(f"{key}={value}" for key, value in kwargs.items()),
        )
        # salt-call exits non-zero when a state fails, so only check the data.
        assert isinstance(ret.data, dict), ret.stderr
        (result,) = ret.data.values()
        return result

    return _run


@pytest.fixture(autouse=True)
def cleanup(salt_call_cli):
    yield
    salt_call_cli.run("neo4j.constraint_drop", "st_unique")
    salt_call_cli.run("neo4j.index_drop", "st_index")


def test_constraint_present_and_absent(state):
    ret = state("constraint_present", "name=st_unique", "label=Person", "properties=email")
    assert ret["result"] is True
    assert ret["changes"]["new"]["labels"] == ["Person"]

    ret = state("constraint_present", "name=st_unique", "label=Person", "properties=email")
    assert ret["result"] is True
    assert not ret["changes"]
    assert "already present" in ret["comment"]

    ret = state("constraint_absent", "name=st_unique")
    assert ret["result"] is True
    assert ret["changes"]["old"]["name"] == "st_unique"

    ret = state("constraint_absent", "name=st_unique")
    assert ret["result"] is True
    assert not ret["changes"]


def test_constraint_present_test_mode(state, salt_call_cli):
    ret = state(
        "constraint_present", "name=st_unique", "label=Person", "properties=email", test=True
    )
    assert ret["result"] is None
    assert salt_call_cli.run("neo4j.constraint_exists", "st_unique").data is False


def test_constraint_present_different_definition_fails(state):
    state("constraint_present", "name=st_unique", "label=Person", "properties=email")
    ret = state("constraint_present", "name=st_unique", "label=Person", "properties=other")
    assert ret["result"] is False
    assert "different definition" in ret["comment"]


def test_index_present_and_absent(state):
    ret = state("index_present", "name=st_index", "label=Person", "properties=name")
    assert ret["result"] is True
    assert ret["changes"]["new"]["type"] == "range"

    ret = state("index_present", "name=st_index", "label=Person", "properties=name")
    assert not ret["changes"]

    ret = state("index_present", "name=st_index", "label=Person", "properties=name", type="text")
    assert ret["result"] is False

    ret = state("index_absent", "name=st_index")
    assert ret["result"] is True
    assert ret["changes"]["old"]["name"] == "st_index"
