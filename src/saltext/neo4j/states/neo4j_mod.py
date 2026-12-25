"""
Manage the schema of a Neo4j database.

.. versionadded:: 0.1.0

The connection is configured as described in the
:py:mod:`neo4j execution module <saltext.neo4j.modules.neo4j_mod>`.
Every state accepts the ``profile``, ``uri``, ``user``, ``password`` and
``database`` arguments to override it.

.. code-block:: yaml

    Person emails are unique:
      neo4j.constraint_present:
        - name: person_email_unique
        - label: Person
        - properties: email

    Persons are searchable by name:
      neo4j.index_present:
        - name: person_name
        - label: Person
        - properties: name
"""

import logging

from salt.exceptions import CommandExecutionError
from salt.exceptions import SaltInvocationError

log = logging.getLogger(__name__)

__virtualname__ = "neo4j"


def __virtual__():
    if "neo4j.ping" not in __salt__:
        return False, "The 'neo4j' execution module is not available"
    return __virtualname__


def _ret(name):
    return {"name": name, "changes": {}, "result": True, "comment": ""}


def _desired(label, properties, type_, entity):
    if isinstance(properties, str):
        properties = [properties]
    return {
        "type": type_,
        "entity": entity,
        "labels": [label],
        "properties": list(properties or []),
    }


def _differences(existing, desired):
    return {
        key: {"existing": existing.get(key), "desired": value}
        for key, value in desired.items()
        if existing.get(key) != value
    }


def _present(ret, kind, name, desired, connection):
    """
    Shared implementation of ``constraint_present`` and ``index_present``.
    """
    get = __salt__[f"neo4j.{kind}_get"]
    create = __salt__[f"neo4j.{kind}_create"]
    try:
        existing = get(name, **connection)
        if existing:
            diff = _differences(existing, desired)
            if diff:
                ret["result"] = False
                ret["comment"] = (
                    f"The {kind} '{name}' exists with a different definition: {diff}. "
                    f"Drop it first, it is not changed automatically."
                )
            else:
                ret["comment"] = f"The {kind} '{name}' is already present"
            return ret
        if __opts__["test"]:
            ret["result"] = None
            ret["comment"] = f"The {kind} '{name}' would be created"
            ret["changes"] = {"new": desired}
            return ret
        create(
            name,
            desired["labels"][0],
            desired["properties"],
            type=desired["type"],
            entity=desired["entity"],
            **connection,
        )
    except (CommandExecutionError, SaltInvocationError) as err:
        ret["result"] = False
        ret["comment"] = str(err)
        return ret
    ret["comment"] = f"The {kind} '{name}' was created"
    ret["changes"] = {"new": desired}
    return ret


def _absent(ret, kind, name, connection):
    """
    Shared implementation of ``constraint_absent`` and ``index_absent``.
    """
    try:
        existing = __salt__[f"neo4j.{kind}_get"](name, **connection)
        if not existing:
            ret["comment"] = f"The {kind} '{name}' is already absent"
            return ret
        if __opts__["test"]:
            ret["result"] = None
            ret["comment"] = f"The {kind} '{name}' would be dropped"
            ret["changes"] = {"old": existing}
            return ret
        __salt__[f"neo4j.{kind}_drop"](name, **connection)
    except (CommandExecutionError, SaltInvocationError) as err:
        ret["result"] = False
        ret["comment"] = str(err)
        return ret
    ret["comment"] = f"The {kind} '{name}' was dropped"
    ret["changes"] = {"old": existing}
    return ret


def constraint_present(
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
    Ensure a constraint exists.

    If a constraint with the same name but a different definition exists, the
    state fails. It never drops constraints implicitly.

    name
        The name of the constraint.

    label
        The node label, or the relationship type when ``entity`` is ``relationship``.

    properties
        A property name or a list of property names.

    type
        One of ``unique`` (the default), ``key`` or ``not_null``.
        ``key`` and ``not_null`` require Neo4j Enterprise Edition.

    entity
        Either ``node`` (the default) or ``relationship``.
    """
    connection = {
        "profile": profile,
        "uri": uri,
        "user": user,
        "password": password,
        "database": database,
    }
    return _present(
        _ret(name),
        "constraint",
        name,
        _desired(label, properties, type, entity),
        connection,
    )


def constraint_absent(
    name, profile=None, uri=None, user=None, password=None, database=None
):  # pylint: disable=duplicate-code
    """
    Ensure a constraint does not exist.

    name
        The name of the constraint.
    """
    connection = {
        "profile": profile,
        "uri": uri,
        "user": user,
        "password": password,
        "database": database,
    }
    return _absent(_ret(name), "constraint", name, connection)


def index_present(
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
    Ensure an index exists.

    If an index with the same name but a different definition exists, the
    state fails. It never drops indexes implicitly.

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
    """
    connection = {
        "profile": profile,
        "uri": uri,
        "user": user,
        "password": password,
        "database": database,
    }
    return _present(
        _ret(name),
        "index",
        name,
        _desired(label, properties, type, entity),
        connection,
    )


def index_absent(
    name, profile=None, uri=None, user=None, password=None, database=None
):  # pylint: disable=duplicate-code
    """
    Ensure an index does not exist.

    name
        The name of the index.
    """
    connection = {
        "profile": profile,
        "uri": uri,
        "user": user,
        "password": password,
        "database": database,
    }
    return _absent(_ret(name), "index", name, connection)
