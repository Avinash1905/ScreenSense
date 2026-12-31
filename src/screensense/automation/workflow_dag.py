"""Directed acyclic graph (DAG) workflow execution engine."""

from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import Enum
import time
from typing import Any


class WorkflowError(Exception):
    """Base exception for DAG definition and validation errors."""


class NodeStatus(str, Enum):
    """Lifecycle outcome of a workflow DAG node."""

    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"


NodeFn = Callable[[Mapping[str, Any]], Any]


@dataclass(frozen=True)
class WorkflowNode:
    """Single executable step inside a WorkflowDAG."""

    node_id: str
    handler: NodeFn
    depends_on: tuple[str, ...] = ()
    retries: int = 0
    allow_failure: bool = False
    description: str = ""

    def __post_init__(self) -> None:
        if not self.node_id.strip():
            raise WorkflowError("node_id must be non-empty")
        if self.retries < 0:
            raise WorkflowError("retries must be non-negative")


@dataclass(frozen=True)
class NodeExecutionResult:
    """Recorded result for an executed or skipped node."""

    node_id: str
    status: NodeStatus
    attempts: int
    output: Any = None
    error: str = ""
    duration_ms: float = 0.0


@dataclass(frozen=True)
class WorkflowRunReport:
    """Complete execution trace returned by WorkflowDAG.run()."""

    workflow_name: str
    succeeded: bool
    execution_order: tuple[str, ...]
    node_results: dict[str, NodeExecutionResult] = field(default_factory=dict)
    total_duration_ms: float = 0.0

    @property
    def outputs(self) -> dict[str, Any]:
        return {
            nid: res.output
            for nid, res in self.node_results.items()
            if res.status == NodeStatus.SUCCEEDED
        }


class WorkflowDAG:
    """Validated DAG workflow supporting topological planning and execution."""

    def __init__(self, name: str) -> None:
        if not name.strip():
            raise WorkflowError("Workflow name must be non-empty")
        self.name = name
        self._nodes: dict[str, WorkflowNode] = {}

    def add_node(
        self,
        node_id: str,
        handler: NodeFn,
        depends_on: tuple[str, ...] | list[str] = (),
        *,
        retries: int = 0,
        allow_failure: bool = False,
        description: str = "",
    ) -> WorkflowNode:
        """Register a new node in the workflow graph."""
        if node_id in self._nodes:
            raise WorkflowError(f"Duplicate node_id: '{node_id}'")
        node = WorkflowNode(
            node_id=node_id,
            handler=handler,
            depends_on=tuple(dict.fromkeys(depends_on)),
            retries=retries,
            allow_failure=allow_failure,
            description=description,
        )
        self._nodes[node_id] = node
        return node

    def _validate_dependencies(self) -> tuple[dict[str, int], dict[str, list[str]]]:
        in_degree: dict[str, int] = {}
        dependents: dict[str, list[str]] = defaultdict(list)
        for node_id, node in self._nodes.items():
            in_degree[node_id] = 0
        for node_id, node in self._nodes.items():
            for dep in node.depends_on:
                if dep == node_id:
                    raise WorkflowError(f"Self-dependency detected on node '{node_id}'")
                if dep not in self._nodes:
                    raise WorkflowError(f"Node '{node_id}' depends on unknown node '{dep}'")
                in_degree[node_id] += 1
                dependents[dep].append(node_id)
        return in_degree, dependents

    def execution_layers(self) -> list[list[str]]:
        """Group nodes into dependency-free topological execution layers."""
        in_degree, dependents = self._validate_dependencies()
        ready = deque(sorted(nid for nid, deg in in_degree.items() if deg == 0))
        layers: list[list[str]] = []
        visited = 0

        while ready:
            layer = list(ready)
            ready.clear()
            layers.append(layer)
            next_ready: list[str] = []
            for nid in layer:
                visited += 1
                for child in dependents[nid]:
                    in_degree[child] -= 1
                    if in_degree[child] == 0:
                        next_ready.append(child)
            ready.extend(sorted(next_ready))

        if visited != len(self._nodes):
            remaining = sorted(nid for nid, deg in in_degree.items() if deg > 0)
            raise WorkflowError(f"Cycle detected involving nodes: {', '.join(remaining)}")
        return layers

    def topological_order(self) -> list[str]:
        """Return a deterministic topological ordering of node IDs."""
        return [nid for layer in self.execution_layers() for nid in layer]

    def run(self, initial_context: Mapping[str, Any] | None = None) -> WorkflowRunReport:
        """Execute all nodes in topological order with retry and skip semantics."""
        start_all = time.perf_counter()
        order = self.topological_order()
        context: dict[str, Any] = dict(initial_context or {})
        results: dict[str, NodeExecutionResult] = {}
        overall_ok = True

        for node_id in order:
            node = self._nodes[node_id]
            failed_deps = [
                dep
                for dep in node.depends_on
                if results[dep].status in (NodeStatus.FAILED, NodeStatus.SKIPPED)
                and not self._nodes[dep].allow_failure
            ]
            if failed_deps:
                results[node_id] = NodeExecutionResult(
                    node_id=node_id,
                    status=NodeStatus.SKIPPED,
                    attempts=0,
                    error=f"Skipped due to upstream failure: {', '.join(failed_deps)}",
                )
                overall_ok = False
                continue

            node_start = time.perf_counter()
            last_error = ""
            attempts = 0
            succeeded = False
            output: Any = None
            node_input: dict[str, Any] = dict(context)
            node_input["deps"] = {dep: results[dep].output for dep in node.depends_on}

            for attempt in range(1, node.retries + 2):
                attempts = attempt
                try:
                    output = node.handler(node_input)
                    succeeded = True
                    break
                except Exception as exc:
                    last_error = str(exc)

            elapsed_ms = (time.perf_counter() - node_start) * 1000.0
            if succeeded:
                context[node_id] = output
                results[node_id] = NodeExecutionResult(
                    node_id=node_id,
                    status=NodeStatus.SUCCEEDED,
                    attempts=attempts,
                    output=output,
                    duration_ms=round(elapsed_ms, 3),
                )
            else:
                results[node_id] = NodeExecutionResult(
                    node_id=node_id,
                    status=NodeStatus.FAILED,
                    attempts=attempts,
                    error=last_error,
                    duration_ms=round(elapsed_ms, 3),
                )
                if not node.allow_failure:
                    overall_ok = False

        total_ms = (time.perf_counter() - start_all) * 1000.0
        return WorkflowRunReport(
            workflow_name=self.name,
            succeeded=overall_ok,
            execution_order=tuple(order),
            node_results=results,
            total_duration_ms=round(total_ms, 3),
        )
