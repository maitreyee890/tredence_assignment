from __future__ import annotations

import re
from typing import Any, Dict, List

from .engine import Condition, Edge, Graph, Node, ToolRegistry


def register_code_review_tools(registry: ToolRegistry) -> None:
    registry.register("extract_functions", extract_functions)
    registry.register("check_complexity", check_complexity)
    registry.register("detect_issues", detect_issues)
    registry.register("suggest_improvements", suggest_improvements)
    registry.register("assess_quality", assess_quality)


def build_code_review_graph(registry: ToolRegistry) -> Graph:
    nodes = {
        "extract": Node(name="extract", tool_name="extract_functions"),
        "complexity": Node(name="complexity", tool_name="check_complexity"),
        "issues": Node(name="issues", tool_name="detect_issues"),
        "suggest": Node(name="suggest", tool_name="suggest_improvements"),
        "assess": Node(name="assess", tool_name="assess_quality"),
    }

    edges = [
        Edge(source="extract", target="complexity"),
        Edge(source="complexity", target="issues"),
        Edge(source="issues", target="suggest"),
        Edge(source="suggest", target="assess"),
        Edge(
            source="assess",
            target="issues",
            condition=Condition(key="quality_score", op="<", value=lambda state: state.get("quality_threshold", 0.85)),
        ),
    ]

    return Graph(start_node="extract", nodes=nodes, edges=edges, max_steps=25)


async def extract_functions(state: Dict[str, Any]) -> Dict[str, Any]:
    code = state.get("code", "")
    function_pattern = re.compile(r"^def\\s+(\\w+)\\s*\\(", re.MULTILINE)
    functions = function_pattern.findall(code)
    functions_data = []
    for name in functions:
        snippet = _extract_function_body(code, name)
        functions_data.append({"name": name, "body": snippet})
    state.update({"functions": functions_data, "function_count": len(functions_data)})
    return state


async def check_complexity(state: Dict[str, Any]) -> Dict[str, Any]:
    functions = state.get("functions", [])
    complexities = []
    for func in functions:
        body = func.get("body", "")
        branches = len(re.findall(r"\\bif\\b|\\bfor\\b|\\bwhile\\b|\\btry\\b", body))
        lines = len(body.splitlines()) or 1
        score = min(1.0, (branches / lines) + (lines / 50.0))
        complexities.append({"name": func.get("name"), "complexity": round(score, 3)})
    avg_complexity = round(sum(item["complexity"] for item in complexities) / len(complexities), 3) if complexities else 0.0
    state.update({"complexities": complexities, "avg_complexity": avg_complexity})
    return state


async def detect_issues(state: Dict[str, Any]) -> Dict[str, Any]:
    code = state.get("code", "")
    issues = []
    long_lines = [line for line in code.splitlines() if len(line) > 88]
    if long_lines:
        issues.append({"type": "style", "detail": "Lines exceed 88 characters", "count": len(long_lines)})
    if state.get("avg_complexity", 0) > 0.6:
        issues.append({"type": "complexity", "detail": "High average complexity", "count": 1})
    if "todo" in code.lower():
        issues.append({"type": "quality", "detail": "TODOs present", "count": code.lower().count("todo")})
    state.update({"issues": issues, "issue_count": sum(item.get("count", 1) for item in issues)})
    return state


async def suggest_improvements(state: Dict[str, Any]) -> Dict[str, Any]:
    suggestions: List[str] = []
    for issue in state.get("issues", []):
        issue_type = issue.get("type")
        if issue_type == "style":
            suggestions.append("Wrap long lines to improve readability.")
        if issue_type == "complexity":
            suggestions.append("Break complex functions into smaller helpers.")
        if issue_type == "quality":
            suggestions.append("Resolve TODO items or convert them into tickets.")
    if not suggestions:
        suggestions.append("Codebase looks clean; keep existing standards.")
    state.update({"suggestions": suggestions})
    return state


async def assess_quality(state: Dict[str, Any]) -> Dict[str, Any]:
    issue_penalty = min(0.7, 0.1 * state.get("issue_count", 0))
    complexity_penalty = min(0.3, state.get("avg_complexity", 0) / 2)
    base = 1.0 - issue_penalty - complexity_penalty
    quality_score = max(0.0, round(base, 3))
    threshold = state.get("quality_threshold", 0.85)
    state.update({"quality_score": quality_score, "quality_threshold": threshold})
    return state


def _extract_function_body(code: str, function_name: str) -> str:
    pattern = re.compile(rf"def\\s+{re.escape(function_name)}\\s*\\([^)]*\\):\\n((?:\\s+.+\\n?)*)", re.MULTILINE)
    match = pattern.search(code)
    if not match:
        return ""
    body_lines = match.group(1).splitlines()
    trimmed = [line.strip() for line in body_lines]
    return "\\n".join(trimmed)
