import logging
import os
import time

import pytest
from neo4j import GraphDatabase
from saltfactories.utils import random_string

from saltext.neo4j import PACKAGE_ROOT

# Reset the root logger to its default level(because salt changed it)
logging.root.setLevel(logging.WARNING)


# This swallows all logging to stdout.
# To show select logs, set --log-cli-level=<level>
for handler in logging.root.handlers[:]:  # pragma: no cover
    logging.root.removeHandler(handler)
    handler.close()


@pytest.fixture(scope="session")
def salt_factories_config():  # pragma: no cover
    """
    Return a dictionary with the keyword arguments for FactoriesManager
    """
    return {
        "code_dir": str(PACKAGE_ROOT),
        "inject_sitecustomize": "COVERAGE_PROCESS_START" in os.environ,
        "start_timeout": 120 if os.environ.get("CI") else 60,
    }


@pytest.fixture(scope="package")
def master_config():  # pragma: no cover
    """
    Salt master configuration overrides for integration tests.
    """
    return {}


@pytest.fixture(scope="package")
def master(salt_factories, master_config):  # pragma: no cover
    return salt_factories.salt_master_daemon(random_string("master-"), overrides=master_config)


@pytest.fixture(scope="package")
def minion_config():  # pragma: no cover
    """
    Salt minion configuration overrides for integration tests.
    """
    return {}


@pytest.fixture(scope="package")
def minion(master, minion_config):  # pragma: no cover
    return master.salt_minion_daemon(random_string("minion-"), overrides=minion_config)


NEO4J_IMAGE = os.environ.get("NEO4J_IMAGE", "docker.io/library/neo4j:5")
NEO4J_USER = "neo4j"
NEO4J_PASSWORD = "salt-testing-password"  # nosec - throwaway container


@pytest.fixture(scope="session")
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
