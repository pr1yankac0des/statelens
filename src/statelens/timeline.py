"""Timeline and call-tree construction.

While `Event` objects are stored as a flat, sequential list (that's what
makes replay trivial — just walk the list), most consumers — the HTML
report's function tree, `statelens report`'s summary, third-party plugins —
want a hierarchical view: which calls were made, in what order, nested under
which parent call. `build_call_tree` and `Timeline` provide that view without
requiring storage itself to be hierarchical.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from statelens.events import (
    CallEvent,
    Event,
    EventType,
    ExceptionEvent,
    ReturnEvent,
    VariableChangeEvent,
)


@dataclass(slots=True)
class CallNode:
    """One node in the reconstructed call tree — a single function invocation."""

    call_id: int
    function_name: str
    filename: str
    lineno: int
    depth: int
    call_event: CallEvent
    return_event: ReturnEvent | None = None
    exception_event: ExceptionEvent | None = None
    variable_changes: list[VariableChangeEvent] = field(default_factory=list)
    children: list[CallNode] = field(default_factory=list)

    @property
    def duration_seconds(self) -> float:
        return self.return_event.duration_seconds if self.return_event else 0.0

    @property
    def raised(self) -> bool:
        return self.exception_event is not None

    @property
    def returned(self) -> bool:
        return self.return_event is not None

    def to_dict(self) -> dict[str, object]:
        return {
            "call_id": self.call_id,
            "function_name": self.function_name,
            "filename": self.filename,
            "lineno": self.lineno,
            "depth": self.depth,
            "duration_seconds": self.duration_seconds,
            "raised": self.raised,
            "returned": self.returned,
            "return_value_repr": self.return_event.return_value_repr if self.return_event else None,
            "args": [a.to_dict() for a in self.call_event.args],
            "variable_changes": [v.to_dict() for v in self.variable_changes],
            "children": [c.to_dict() for c in self.children],
        }


@dataclass(slots=True)
class Timeline:
    """A fully reconstructed view of a session: flat events + call tree + roots."""

    events: list[Event]
    roots: list[CallNode]
    nodes_by_call_id: dict[int, CallNode]

    def total_duration(self) -> float:
        starts = [e.timestamp for e in self.events]
        return max(starts) - min(starts) if starts else 0.0

    def exceptions(self) -> list[ExceptionEvent]:
        return [e for e in self.events if isinstance(e, ExceptionEvent)]

    def find_call(self, call_id: int) -> CallNode | None:
        return self.nodes_by_call_id.get(call_id)


def build_call_tree(events: list[Event]) -> Timeline:
    """Reconstruct a hierarchical call tree from a flat, sequential event list.

    Runs in O(n) over the event list. Because CALL/RETURN events are always
    balanced within a single thread's stack (guaranteed by the tracer), a
    single pass with a per-thread stack is sufficient — no need to look ahead
    or backtrack.
    """
    nodes_by_call_id: dict[int, CallNode] = {}
    roots: list[CallNode] = []
    stacks: dict[int, list[CallNode]] = {}

    for event in events:
        if event.event_type == EventType.CALL and isinstance(event, CallEvent):
            assert event.call_id is not None
            node = CallNode(
                call_id=event.call_id,
                function_name=event.location.function_name if event.location else "<unknown>",
                filename=event.location.filename if event.location else "",
                lineno=event.location.lineno if event.location else 0,
                depth=event.depth,
                call_event=event,
            )
            nodes_by_call_id[event.call_id] = node
            stack = stacks.setdefault(event.thread_id, [])
            if stack:
                stack[-1].children.append(node)
            else:
                roots.append(node)
            stack.append(node)

        elif event.event_type == EventType.RETURN and isinstance(event, ReturnEvent):
            stack = stacks.get(event.thread_id, [])
            if stack:
                node = stack.pop()
                node.return_event = event

        elif event.event_type == EventType.VARIABLE_CHANGE and isinstance(
            event, VariableChangeEvent
        ):
            if event.call_id is not None and event.call_id in nodes_by_call_id:
                nodes_by_call_id[event.call_id].variable_changes.append(event)

        elif event.event_type == EventType.EXCEPTION and isinstance(event, ExceptionEvent):
            if event.call_id is not None and event.call_id in nodes_by_call_id:
                nodes_by_call_id[event.call_id].exception_event = event

    return Timeline(events=events, roots=roots, nodes_by_call_id=nodes_by_call_id)
