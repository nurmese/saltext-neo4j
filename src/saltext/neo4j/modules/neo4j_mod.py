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


def _format_error(err):
    """
    Render a driver error as ``<neo4j code>: <message>`` when the server
    provided both, which avoids the verbose GQL status details.
    """
    if isinstance(err, Neo4jError):
        code = getattr(err, "code", None)
        message = getattr(err, "message", None)
        if code and message:
            return f"{code}: {message}"
    return str(err)


def _run(cypher, params=None, read_only=False, **connection):
    """
    Run a query and return the records as a list of serializable dictionaries.
    ``connection`` is passed to :py:func:`_get_config`.
    """
    with _connect(**connection) as (driver, config):
        try:
            records, _, _ = driver.execute_query(
                cypher,
                parameters_=params,
                database_=config["database"],
                routing_=RoutingControl.READ if read_only else RoutingControl.WRITE,
            )
        except (DriverError, Neo4jError, OSError) as err:
            raise CommandExecutionError(f"Neo4j query failed: {_format_error(err)}") from err
    return [_to_native(record.data()) for record in records]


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
            log.debug("Neo4j ping failed: %s", _format_error(err))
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

    return _run(
        cypher,
        params=params,
        read_only=read_only,
        profile=profile,
        uri=uri,
        user=user,
        password=password,
        database=database,
    )


# Schema management (constraints and indexes)
#
# Names, labels and property keys cannot be passed as query parameters in
# schema commands, so they are validated and escaped as identifiers instead.

_CONSTRAINT_TYPES = {
    "UNIQUENESS": "unique",
    "NODE_KEY": "key",
    "RELATIONSHIP_KEY": "key",
    "NODE_PROPERTY_EXISTENCE": "not_null",
    "RELATIONSHIP_PROPERTY_EXISTENCE": "not_null",
}
_INDEX_TYPES = ("range", "text", "point")


def _quote(identifier, what):
    """
    Validate a Cypher identifier and return it escaped with backticks.
    """
    if not isinstance(identifier, str) or not identifier or "\x00" in identifier:
        raise SaltInvocationError(f"'{what}' must be a non-empty string")
    return "`" + identifier.replace("`", "``") + "`"


def _property_list(properties):
    if isinstance(properties, str):
        properties = [properties]
    if not isinstance(properties, (list, tuple)) or not properties:
        raise SaltInvocationError("'properties' must be a property name or a list of them")
    return list(properties)


def _schema_target(entity, label, properties):
    """
    Return the ``(pattern, property expression)`` pair used in schema commands.
    """
    quoted_label = _quote(label, "label")
    if entity == "node":
        pattern = f"(e:{quoted_label})"
    elif entity == "relationship":
        pattern = f"()-[e:{quoted_label}]-()"
    else:
        raise SaltInvocationError("'entity' must be either 'node' or 'relationship'")
    props = ", ".join(f"e.{_quote(prop, 'properties')}" for prop in properties)
    return pattern, props


def _normalize_constraint(row):
    return {
        "name": row["name"],
        "type": _CONSTRAINT_TYPES.get(row["type"], str(row["type"]).lower()),
        "entity": str(row["entityType"]).lower(),
        "labels": row["labelsOrTypes"],
        "properties": row["properties"],
    }


def _normalize_index(row):
    return {
        "name": row["name"],
        "type": str(row["type"]).lower(),
        "entity": str(row["entityType"]).lower(),
        "labels": row["labelsOrTypes"],
        "properties": row["properties"],
        "state": row["state"],
        "constraint": row["owningConstraint"],
    }


_SHOW_CONSTRAINTS = "SHOW CONSTRAINTS YIELD name, type, entityType, labelsOrTypes, properties"
_SHOW_INDEXES = (
    "SHOW INDEXES YIELD name, type, entityType, labelsOrTypes, properties, state, owningConstraint"
)


def constraint_list(profile=None, uri=None, user=None, password=None, database=None):
    """
    List all constraints of the database.

    Each constraint is a dictionary with the keys ``name``, ``type``
    (``unique``, ``key``, ``not_null`` or the lowercase server type), ``entity``
    (``node`` or ``relationship``), ``labels`` and ``properties``.

    The connection arguments (``profile``, ``uri``, ``user``, ``password``,
    ``database``) are described in :py:func:`neo4j.query <saltext.neo4j.modules.neo4j_mod.query>`.

    CLI Example:

    .. code-block:: bash

        salt '*' neo4j.constraint_list
    """
    rows = _run(
        _SHOW_CONSTRAINTS,
        read_only=True,
        profile=profile,
        uri=uri,
        user=user,
        password=password,
        database=database,
    )
    return [_normalize_constraint(row) for row in rows]


def constraint_get(name, profile=None, uri=None, user=None, password=None, database=None):
    """
    Return the constraint with the given name as a dictionary, or ``None``
    if it does not exist. See :py:func:`constraint_list` for the format.

    name
        The name of the constraint.

    CLI Example:

    .. code-block:: bash

        salt '*' neo4j.constraint_get person_name_unique
    """
    if not name or not isinstance(name, str):
        raise SaltInvocationError("A constraint name is required")
    rows = _run(
        f"{_SHOW_CONSTRAINTS} WHERE name = $name",
        params={"name": name},
        read_only=True,
        profile=profile,
        uri=uri,
        user=user,
        password=password,
        database=database,
    )
    return _normalize_constraint(rows[0]) if rows else None


def constraint_exists(name, profile=None, uri=None, user=None, password=None, database=None):
    """
    Check whether a constraint with the given name exists.

    name
        The name of the constraint.

    CLI Example:

    .. code-block:: bash

        salt '*' neo4j.constraint_exists person_name_unique
    """
    return (
        constraint_get(
            name, profile=profile, uri=uri, user=user, password=password, database=database
        )
        is not None
    )


def constraint_create(
    name,
    label,
    properties,
    type="unique",  # pylint: disable=redefined-builtin
    entity="node",
    profile=None,
    uri=None,
    user=None,
    password=None,
    database=None,
):
    """
    Create a constraint if no constraint with that name exists yet.

    This does not check that an existing constraint has the same definition.
    Use :py:func:`constraint_get` for that.

    name
        The name of the constraint.

    label
        The node label, or the relationship type when ``entity`` is ``relationship``.

    properties
        A property name or a list of property names.

    type
        One of ``unique``, ``key`` (node/relationship key) or ``not_null``
        (property existence). Defaults to ``unique``.

        .. note::
            ``key`` and ``not_null`` constraints require Neo4j Enterprise Edition.

    entity
        Either ``node`` (the default) or ``relationship``.

    CLI Example:

    .. code-block:: bash

        salt '*' neo4j.constraint_create person_email_unique Person email
        salt '*' neo4j.constraint_create person_key Person '[first, last]' type=key
    """
    props = _property_list(properties)
    pattern, expr = _schema_target(entity, label, props)
    if type == "unique":
        requirement = f"({expr}) IS UNIQUE"
    elif type == "key":
        requirement = f"({expr}) IS {entity.upper()} KEY"
    elif type == "not_null":
        if len(props) != 1:
            raise SaltInvocationError("A 'not_null' constraint takes exactly one property")
        requirement = f"{expr} IS NOT NULL"
    else:
        raise SaltInvocationError("'type' must be one of 'unique', 'key' or 'not_null'")
    _run(
        f"CREATE CONSTRAINT {_quote(name, 'name')} IF NOT EXISTS FOR {pattern} REQUIRE {requirement}",
        profile=profile,
        uri=uri,
        user=user,
        password=password,
        database=database,
    )
    return True


def constraint_drop(name, profile=None, uri=None, user=None, password=None, database=None):
    """
    Drop a constraint if it exists.

    name
        The name of the constraint.

    CLI Example:

    .. code-block:: bash

        salt '*' neo4j.constraint_drop person_email_unique
    """
    _run(
        f"DROP CONSTRAINT {_quote(name, 'name')} IF EXISTS",
        profile=profile,
        uri=uri,
        user=user,
        password=password,
        database=database,
    )
    return True


def index_list(profile=None, uri=None, user=None, password=None, database=None):
    """
    List all indexes of the database, including the ones backing constraints.

    Each index is a dictionary with the keys ``name``, ``type`` (e.g. ``range``,
    ``text``, ``point``, ``lookup``), ``entity`` (``node`` or ``relationship``),
    ``labels``, ``properties``, ``state`` and ``constraint`` (the name of the
    constraint owning the index, or ``None``).

    The connection arguments (``profile``, ``uri``, ``user``, ``password``,
    ``database``) are described in :py:func:`neo4j.query <saltext.neo4j.modules.neo4j_mod.query>`.

    CLI Example:

    .. code-block:: bash

        salt '*' neo4j.index_list
    """
    rows = _run(
        _SHOW_INDEXES,
        read_only=True,
        profile=profile,
        uri=uri,
        user=user,
        password=password,
        database=database,
    )
    return [_normalize_index(row) for row in rows]


def index_get(name, profile=None, uri=None, user=None, password=None, database=None):
    """
    Return the index with the given name as a dictionary, or ``None``
    if it does not exist. See :py:func:`index_list` for the format.

    name
        The name of the index.

    CLI Example:

    .. code-block:: bash

        salt '*' neo4j.index_get person_name
    """
    if not name or not isinstance(name, str):
        raise SaltInvocationError("An index name is required")
    rows = _run(
        f"{_SHOW_INDEXES} WHERE name = $name",
        params={"name": name},
        read_only=True,
        profile=profile,
        uri=uri,
        user=user,
        password=password,
        database=database,
    )
    return _normalize_index(rows[0]) if rows else None


def index_exists(name, profile=None, uri=None, user=None, password=None, database=None):
    """
    Check whether an index with the given name exists.

    name
        The name of the index.

    CLI Example:

    .. code-block:: bash

        salt '*' neo4j.index_exists person_name
    """
    return (
        index_get(name, profile=profile, uri=uri, user=user, password=password, database=database)
        is not None
    )


def index_create(
    name,
    label,
    properties,
    type="range",  # pylint: disable=redefined-builtin
    entity="node",
    profile=None,
    uri=None,
    user=None,
    password=None,
    database=None,
):
    """
    Create an index if no index with that name exists yet.

    This does not check that an existing index has the same definition.
    Use :py:func:`index_get` for that.

    name
        The name of the index.

    label
        The node label, or the relationship type when ``entity`` is ``relationship``.

    properties
        A property name or a list of property names. ``text`` and ``point``
        indexes take exactly one property.

    type
        One of ``range`` (the default), ``text`` or ``point``.

    entity
        Either ``node`` (the default) or ``relationship``.

    CLI Example:

    .. code-block:: bash

        salt '*' neo4j.index_create person_name Person name
        salt '*' neo4j.index_create person_bio Person bio type=text
    """
    if type not in _INDEX_TYPES:
        raise SaltInvocationError(f"'type' must be one of {', '.join(_INDEX_TYPES)}")
    props = _property_list(properties)
    if type != "range" and len(props) != 1:
        raise SaltInvocationError(f"A '{type}' index takes exactly one property")
    pattern, expr = _schema_target(entity, label, props)
    _run(
        f"CREATE {type.upper()} INDEX {_quote(name, 'name')} IF NOT EXISTS "
        f"FOR {pattern} ON ({expr})",
        profile=profile,
        uri=uri,
        user=user,
        password=password,
        database=database,
    )
    return True


def index_drop(name, profile=None, uri=None, user=None, password=None, database=None):
    """
    Drop an index if it exists. Indexes that back a constraint cannot be
    dropped on their own, drop the constraint instead.

    name
        The name of the index.

    CLI Example:

    .. code-block:: bash

        salt '*' neo4j.index_drop person_name
    """
    _run(
        f"DROP INDEX {_quote(name, 'name')} IF EXISTS",
        profile=profile,
        uri=uri,
        user=user,
        password=password,
        database=database,
    )
    return True
