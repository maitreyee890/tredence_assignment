from __future__ import annotations

import asyncio
import os
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .engine import Condition, Edge, Graph, GraphRunner, GraphStore, LogEntry, Node, ToolRegistry
from .workflows import build_code_review_graph, register_code_review_tools


load_dotenv()

app = FastAPI(title="Workflow Engine")

registry = ToolRegistry()
register_code_review_tools(registry)
store = GraphStore()
runner = GraphRunner(registry)


class ConditionModel(BaseModel):
    key: str
    op: str
    value: Any


class EdgeModel(BaseModel):
    source: str
    target: Optional[str] = None
    condition: Optional[ConditionModel] = None


class NodeModel(BaseModel):
    name: str
    tool_name: str


class GraphCreateRequest(BaseModel):
    start_node: str
    nodes: List[NodeModel]
    edges: List[EdgeModel]
    graph_id: Optional[str] = None
    max_steps: int = Field(default=50, ge=1, le=500)


class GraphCreateResponse(BaseModel):
    graph_id: str


class GraphRunRequest(BaseModel):
    graph_id: str
    initial_state: Dict[str, Any] = Field(default_factory=dict)


class LogEntryModel(BaseModel):
    node: str
    state: Dict[str, Any]
    message: str


class GraphRunResponse(BaseModel):
    run_id: str
    final_state: Dict[str, Any]
    log: List[LogEntryModel]
    completed: bool


class RunStateResponse(BaseModel):
    run_id: str
    state: Optional[Dict[str, Any]]
    log: List[LogEntryModel]


def _condition_from_model(model: ConditionModel) -> Condition:
    return Condition(key=model.key, op=model.op, value=model.value)


def _graph_from_request(payload: GraphCreateRequest) -> Graph:
    node_map = {node.name: Node(name=node.name, tool_name=node.tool_name) for node in payload.nodes}
    edges: List[Edge] = []
    for edge in payload.edges:
        condition = _condition_from_model(edge.condition) if edge.condition else None
        edges.append(Edge(source=edge.source, target=edge.target, condition=condition))
    return Graph(start_node=payload.start_node, nodes=node_map, edges=edges, max_steps=payload.max_steps)


def _serialize_log(log: List[LogEntry]) -> List[LogEntryModel]:
    return [LogEntryModel(node=entry.node, state=entry.state, message=entry.message) for entry in log]


@app.on_event("startup")
async def bootstrap_graph() -> None:
    if not store.graphs:
        graph = build_code_review_graph(registry)
        store.save(graph, graph_id="code_review")


@app.post("/graph/create", response_model=GraphCreateResponse)
async def create_graph(request: GraphCreateRequest) -> GraphCreateResponse:
    graph = _graph_from_request(request)
    graph_id = store.save(graph, graph_id=request.graph_id)
    return GraphCreateResponse(graph_id=graph_id)


@app.post("/graph/run", response_model=GraphRunResponse)
async def run_graph(request: GraphRunRequest) -> GraphRunResponse:
    try:
        graph = store.get(request.graph_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    result = await runner.run(graph, request.initial_state)
    return GraphRunResponse(
        run_id=result.run_id,
        final_state=result.final_state,
        log=_serialize_log(result.log),
        completed=result.completed,
    )


@app.get("/graph/state/{run_id}", response_model=RunStateResponse)
async def get_state(run_id: str) -> RunStateResponse:
    return RunStateResponse(
        run_id=run_id,
        state=runner.get_state(run_id),
        log=_serialize_log(runner.get_log(run_id)),
    )
