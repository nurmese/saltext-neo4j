import pytest

from tests.conftest import NEO4J_PASSWORD
from tests.conftest import NEO4J_USER


@pytest.fixture(scope="package")
def master(master):  # pragma: no cover
    with master.started():
        yield master


@pytest.fixture(scope="package")
def minion(minion):  # pragma: no cover
    with minion.started():
        yield minion


@pytest.fixture
def salt_run_cli(master):  # pragma: no cover
    return master.salt_run_cli()


@pytest.fixture
def salt_cli(master):  # pragma: no cover
    return master.salt_cli()


@pytest.fixture
def salt_call_cli(minion):  # pragma: no cover
    return minion.salt_call_cli()


@pytest.fixture(scope="package")
def minion_config(neo4j_container):  # pragma: no cover
    return {
        "neo4j": {
            "uri": neo4j_container,
            "user": NEO4J_USER,
            "password": NEO4J_PASSWORD,
        },
    }
