"""
Interact with a Neo4j graph database.

.. versionadded:: 0.1.0

Configuration
-------------

Connection settings are read from the minion configuration, the master
configuration (when run via a runner or ``salt-ssh``) or pillar:

.. code-block:: yaml

    neo4j:
      uri: bolt://localhost:7687
      user: neo4j
      password: sup3rs3cr3t
      database: neo4j

Multiple connections can be configured by using named profiles. A profile is a
top-level configuration key holding the same settings. Select it with the
``profile`` argument of each function:

.. code-block:: yaml

    neo4j_prod:
      uri: neo4j+s://graph.example.com:7687
      user: salt
      password: sdb://vault/neo4j/salt

Every function also accepts ``uri``, ``user``, ``password`` and ``database``
arguments, which override the configured values.

If no ``password`` is configured, the connection is made without authentication.

:depends: the ``neo4j`` Python driver, version 5.5 or later
"""

import contextlib
import logging

from salt.exceptions import CommandExecutionError
from salt.exceptions import SaltInvocationError

try:
    from neo4j import GraphDatabase
    from neo4j import RoutingControl
    from neo4j.exceptions import DriverError
    from neo4j.exceptions import Neo4jError

    HAS_NEO4J = True
except ImportError:
    HAS_NEO4J = False

log = logging.getLogger(__name__)

__virtualname__ = "neo4j"

DEFAULT_CONFIG = {
    "uri": "bolt://localhost:7687",
    "user": "neo4j",
    "password": None,
    "database": None,
}


def __virtual__():
    if not HAS_NEO4J:
        return (False, "The 'neo4j' Python driver (>=5.5) is required to use this module")
    return __virtualname__


def _get_config(profile=None, uri=None, user=None, password=None, database=None):
    """
    Build the connection settings from the defaults, the configuration
    (optionally a named profile) and explicit overrides, in that order.
    """
    config = DEFAULT_CONFIG.copy()
    key = profile or "neo4j"
    conf = __salt__["config.option"](key, None)
    if conf:
        if not isinstance(conf, dict):
            raise SaltInvocationError(f"The Neo4j configuration '{key}' must be a dictionary")
        config.update({k: v for k, v in conf.items() if k in DEFAULT_CONFIG})
    elif profile:
        raise SaltInvocationError(f"Could not find a Neo4j profile named '{profile}'")

    overrides = {"uri": uri, "user": user, "password": password, "database": database}
    config.update({k: v for k, v in overrides.items() if v is not None})
    return config


@contextlib.contextmanager
def _connect(**kwargs):
    """
    Context manager that yields ``(driver, config)`` and always closes the driver.
    ``kwargs`` are passed to :py:func:`_get_config`.
    """
    config = _get_config(**kwargs)
    auth = (config["user"], config["password"]) if config["password"] else None
    try:
        driver = GraphDatabase.driver(config["uri"], auth=auth)
    except (DriverError, ValueError) as err:
        raise CommandExecutionError(f"Failed to create Neo4j driver: {err}") from err
    try:
        yield driver, config
    finally:
        driver.close()


def _to_native(value):
    """
    Convert values returned by the driver into types Salt can serialize.
    """
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, dict):
        return {str(k): _to_native(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_to_native(v) for v in value]
    if hasattr(value, "iso_format"):
        # neo4j.time.Date, Time, DateTime
        return value.iso_format()
    return str(value)


def ping(profile=None, uri=None, user=None, password=None):
    """
    Check whether the Neo4j server is reachable and the credentials are valid.

    Returns ``True`` on success and ``False`` otherwise.

    profile
        Name of the configuration profile to use.

    uri
        Connection URI, e.g. ``bolt://localhost:7687``. Overrides the configuration.

    user
        Username. Overrides the configuration.

    password
        Password. Overrides the configuration.

    CLI Example:

    .. code-block:: bash

        salt '*' neo4j.ping
        salt '*' neo4j.ping profile=neo4j_prod
    """
    with _connect(profile=profile, uri=uri, user=user, password=password) as (driver, _):
        try:
            driver.verify_connectivity()
        except (DriverError, Neo4jError, OSError) as err:
            log.debug("Neo4j ping failed: %s", err)
            return False
    return True


def query(
    cypher,
    params=None,
    read_only=False,
    profile=None,
    uri=None,
    user=None,
    password=None,
    database=None,
):
    """
    Run a Cypher query and return the resulting records as a list of dictionaries.

    cypher
        The Cypher query to run.

    params
        A dictionary of query parameters, referenced as ``$name`` in the query.
        Always prefer this over formatting values into the query string.

    read_only
        Route the query to a read replica in a cluster. Defaults to false.

    profile
        Name of the configuration profile to use.

    uri
        Connection URI, e.g. ``bolt://localhost:7687``. Overrides the configuration.

    user
        Username. Overrides the configuration.

    password
        Password. Overrides the configuration.

    database
        Database to run the query against. Overrides the configuration.
        Defaults to the server's default database.

    CLI Example:

    .. code-block:: bash

        salt '*' neo4j.query "MATCH (n:Person) RETURN n.name AS name LIMIT 5"
        salt '*' neo4j.query "MATCH (n:Person {name: $name}) RETURN n" params='{"name": "Alice"}'
    """
    if not cypher or not isinstance(cypher, str):
        raise SaltInvocationError("A Cypher query string is required")
    if params is not None and not isinstance(params, dict):
        raise SaltInvocationError("'params' must be a dictionary")

    with _connect(profile=profile, uri=uri, user=user, password=password, database=database) as (
        driver,
        config,
    ):
        try:
            records, _, _ = driver.execute_query(
                cypher,
                parameters_=params,
                database_=config["database"],
                routing_=RoutingControl.READ if read_only else RoutingControl.WRITE,
            )
        except (DriverError, Neo4jError, OSError) as err:
            raise CommandExecutionError(f"Neo4j query failed: {err}") from err
    return [_to_native(record.data()) for record in records]
