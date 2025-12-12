from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Protocol, Union


class Tool(Protocol):
    async def __call__(self, state: Dict[str, Any]) -> Dict[str, Any]:
        ...


class ToolRegistry:
    """Keeps a registry of callable tools available to nodes."""

    def __init__(self) -> None:
        self._tools: Dict[str, Tool] = {}

    def register(self, name: str, func: Union[Tool, Callable[[Dict[str, Any]], Dict[str, Any]]]) -> None:
        if name in self._tools:
            raise ValueError(f"Tool '{name}' already registered")
        if asyncio.iscoroutinefunction(func):
            self._tools[name] = func  # type: ignore[assignment]
            return

        async def _wrapper(state: Dict[str, Any]) -> Dict[str, Any]:
            return func(state)  # type: ignore[arg-type]

        self._tools[name] = _wrapper

    def get(self, name: str) -> Tool:
        if name not in self._tools:
            raise KeyError(f"Tool '{name}' not found")
        return self._tools[name]


@dataclass
class Condition:
    key: str
    op: str
    value: Any

    def evaluate(self, state: Dict[str, Any]) -> bool:
        left = self._extract(state, self.key)
        if left is None:
            return False
        right = self.value(state) if callable(self.value) else self.value
        if self.op == "==":
            return left == right
        if self.op == "!=":
            return left != right
        if self.op == ">":
            return left > right
        if self.op == ">=":
            return left >= right
        if self.op == "<":
            return left < right
        if self.op == "<=":
            return left <= right
        if self.op == "contains":
            return isinstance(left, (list, str)) and right in left
        raise ValueError(f"Unsupported operator '{self.op}'")

    def _extract(self, state: Dict[str, Any], path: str) -> Any:
        current: Any = state
        for part in path.split("."):
            if isinstance(current, dict):
                current = current.get(part)
            else:
                current = getattr(current, part, None)
        return current


@dataclass
class Edge:
    source: str
    target: Optional[str]
    condition: Optional[Condition] = None

    def is_passable(self, state: Dict[str, Any]) -> bool:
        if self.condition is None:
            return True
        return self.condition.evaluate(state)


@dataclass
class Node:
    name: str
    tool_name: str


@dataclass
class Graph:
    start_node: str
    nodes: Dict[str, Node]
    edges: List[Edge]
    max_steps: int = 50

    def adjacency(self, node: str) -> List[Edge]:
        return [edge for edge in self.edges if edge.source == node]


@dataclass
class LogEntry:
    node: str
    state: Dict[str, Any]
    message: str


@dataclass
class RunResult:
    run_id: str
    final_state: Dict[str, Any]
    log: List[LogEntry]
    completed: bool


class GraphRunner:
    """Executes graphs and tracks intermediate state."""

    def __init__(self, registry: ToolRegistry) -> None:
        self.registry = registry
        self.active_runs: Dict[str, Dict[str, Any]] = {}
        self.logs: Dict[str, List[LogEntry]] = {}

    async def run(self, graph: Graph, initial_state: Dict[str, Any]) -> RunResult:
        run_id = str(uuid.uuid4())
        state: Dict[str, Any] = dict(initial_state)
        log: List[LogEntry] = []
        current = graph.start_node
        steps = 0
        self.active_runs[run_id] = state
        self.logs[run_id] = log

        while current is not None and steps < graph.max_steps:
            node = graph.nodes.get(current)
            if node is None:
                log.append(LogEntry(node=current, state=dict(state), message="node missing"))
                break

            tool = self.registry.get(node.tool_name)
            state = await tool(state)
            steps += 1
            log.append(LogEntry(node=current, state=dict(state), message="ok"))
            self.active_runs[run_id] = state

            next_node = self._next_node(graph, state, current)
            current = next_node

        completed = current is None or steps < graph.max_steps
        result = RunResult(run_id=run_id, final_state=state, log=log, completed=completed)
        self.active_runs.pop(run_id, None)
        return result

    def get_state(self, run_id: str) -> Optional[Dict[str, Any]]:
        return self.active_runs.get(run_id)

    def get_log(self, run_id: str) -> List[LogEntry]:
        return self.logs.get(run_id, [])

    def _next_node(self, graph: Graph, state: Dict[str, Any], current: str) -> Optional[str]:
        for edge in graph.adjacency(current):
            if edge.is_passable(state):
                return edge.target
        return None


class GraphStore:
    """Simple in-memory store for graphs."""

    def __init__(self) -> None:
        self.graphs: Dict[str, Graph] = {}

    def save(self, graph: Graph, graph_id: Optional[str] = None) -> str:
        identifier = graph_id or str(uuid.uuid4())
        self.graphs[identifier] = graph
        return identifier

    def get(self, graph_id: str) -> Graph:
        if graph_id not in self.graphs:
            raise KeyError(f"Graph '{graph_id}' not found")
        return self.graphs[graph_id]
