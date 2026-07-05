"""StateLens: A Time Machine for Python Programs.

StateLens records how a Python program's execution evolves over time —
function calls, line-by-line execution, variable mutations, exceptions, and
memory usage — so you can replay that history after the program has already
finished running, instead of only seeing a final stack trace.

Quick start:

    from statelens import record_script, save_session
    from statelens.storage import JSONSessionStorage

    result = record_script("app.py")
    save_session(result, JSONSessionStorage("session.json"))

Or from the command line:

    $ statelens run app.py
    $ statelens report session.json
    $ statelens replay session.json
"""

from statelens.__version__ import __version__
from statelens.events import (
    CallEvent,
    Event,
    EventType,
    ExceptionEvent,
    LineEvent,
    MemorySampleEvent,
    ReturnEvent,
    VariableChangeEvent,
    VariableSnapshot,
)
from statelens.replay import ProgramState, ReplaySession
from statelens.session import SessionResult, load_session, record_script, save_session
from statelens.storage.base import SessionMetadata, SessionStorage
from statelens.timeline import CallNode, Timeline, build_call_tree
from statelens.tracer import TraceConfig, Tracer

__all__ = [  # noqa: RUF022 - grouped by category, not alphabetical, on purpose
    "__version__",
    # Events
    "Event",
    "EventType",
    "CallEvent",
    "ReturnEvent",
    "LineEvent",
    "VariableChangeEvent",
    "ExceptionEvent",
    "MemorySampleEvent",
    "VariableSnapshot",
    # Tracing
    "Tracer",
    "TraceConfig",
    # Session
    "SessionResult",
    "record_script",
    "save_session",
    "load_session",
    "SessionStorage",
    "SessionMetadata",
    # Timeline
    "Timeline",
    "CallNode",
    "build_call_tree",
    # Replay
    "ReplaySession",
    "ProgramState",
]
