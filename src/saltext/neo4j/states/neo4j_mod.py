"""
Salt state module
"""

import logging

log = logging.getLogger(__name__)

__virtualname__ = "neo4j"


def __virtual__():
    # To force a module not to load return something like:
    #   return (False, "The neo4j state module is not implemented yet")

    # Replace this with your own logic
    if "neo4j.example_function" not in __salt__:
        return False, "The 'neo4j' execution module is not available"
    return __virtualname__


def exampled(name):
    """
    This example function should be replaced
    """
    ret = {"name": name, "changes": {}, "result": False, "comment": ""}
    value = __salt__["neo4j.example_function"](name)
    if value == name:
        ret["result"] = True
        ret["comment"] = f"The 'neo4j.example_function' returned: '{value}'"
    return ret
