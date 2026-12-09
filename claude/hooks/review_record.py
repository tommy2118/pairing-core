"""What both review gates ask about a record file beyond "does it exist": is it in the shape
record-finding reads, and are its findings in a learnings store. The answer comes from the
learnings library, so the shape is defined in one place. This module finds the library and asks
it. When the library is missing or refuses the stores config, it says the record shape was not
checked. When the library refuses a store file, it says it couldn't tell whether a store holds the
record, so the user fixes the store file, not the record.
Specs: tests/test_record_shape_gates.py"""
import os
import sys

DEFAULT_LIB = os.path.expanduser("~/src/learnings/lib")
UNCHECKED = "record shape not checked: {reason}"
STORE_UNCHECKED = "couldn't tell whether a store holds the record: {reason}"


def record_checker(env=os.environ):
    """A function from a record path to (problem, unchecked). A problem holds the action, and an
    unchecked reason only warns; at most one is set. When the library is missing or refuses the
    stores config, every record gets the same unchecked reason."""
    lib = env.get("LEARNINGS_LIB", DEFAULT_LIB)
    if not os.path.isfile(os.path.join(lib, "learnings.py")):
        missing = UNCHECKED.format(reason=f"no learnings library at {lib}")
        return lambda path: (None, missing)
    if lib not in sys.path:
        sys.path.insert(0, lib)
    import learnings

    try:
        stores = learnings.stores_from(env)
    except learnings.Refused as refusal:
        refused = UNCHECKED.format(reason=refusal)
        return lambda path: (None, refused)

    def check(path):
        try:
            status = learnings.record_status(path, stores)
        except learnings.Refused as refusal:
            return None, STORE_UNCHECKED.format(reason=refusal)
        return (status.message if status.state in ("unparsed", "not recorded") else None), None

    return check
