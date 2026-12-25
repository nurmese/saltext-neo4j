import os
import time

import pytest
from neo4j import GraphDatabase
from saltfactories.utils import random_string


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


NEO4J_IMAGE = os.environ.get("NEO4J_IMAGE", "docker.io/library/neo4j:5")
NEO4J_USER = "neo4j"
NEO4J_PASSWORD = "salt-testing-password"  # nosec - throwaway container


@pytest.fixture(scope="package")
def neo4j_container(salt_factories):  # pragma: no cover
    """
    A running Neo4j container. Yields the URI to connect to it.
    """
    container = salt_factories.get_container(
        random_string("neo4j-"),
        NEO4J_IMAGE,
        pull_before_start=True,
        skip_on_pull_failure=True,
        skip_if_docker_client_not_connectable=True,
        start_timeout=180,
        container_run_kwargs={
            "ports": {"7687/tcp": None},
            "environment": {"NEO4J_AUTH": f"{NEO4J_USER}/{NEO4J_PASSWORD}"},
        },
    )

    # Neo4j accepts connections long after the container process started,
    # so wait until the driver can connect.
    def _wait_ready(timeout_seconds=120):
        uri = (
            f"bolt://127.0.0.1:{container.get_host_port_binding(7687, protocol='tcp', ipv6=False)}"
        )
        deadline = time.time() + timeout_seconds
        while time.time() < deadline:
            try:
                with GraphDatabase.driver(uri, auth=(NEO4J_USER, NEO4J_PASSWORD)) as driver:
                    driver.verify_connectivity()
                return True
            except Exception:  # pylint: disable=broad-except
                time.sleep(2)
        return False

    container.container_start_check(lambda *_: _wait_ready())
    with container.started():
        yield f"bolt://127.0.0.1:{container.get_host_port_binding(7687, protocol='tcp', ipv6=False)}"


@pytest.fixture(scope="package")
def minion_config(neo4j_container):  # pragma: no cover
    return {
        "neo4j": {
            "uri": neo4j_container,
            "user": NEO4J_USER,
            "password": NEO4J_PASSWORD,
        },
    }
