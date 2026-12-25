"""
Manage Neo4j.

.. versionadded:: 0.1.0

.. note::
    This state module does not provide any states yet.
"""

import logging

log = logging.getLogger(__name__)

__virtualname__ = "neo4j"


def __virtual__():
    if "neo4j.ping" not in __salt__:
        return False, "The 'neo4j' execution module is not available"
    return __virtualname__
