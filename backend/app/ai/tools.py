"""Tool registry. Math is the first specialist tool; add web search, RAG etc. by registering more."""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable

import numpy as np
import sympy as sp

from ..math_engine import calculus as ca, circuits as ci, linear_algebra as la
from .base import ToolSpec


def to_jsonable(o: Any) -> Any:
    if isinstance(o, (str, int, float, bool)) or o is None:
        return o
    if isinstance(o, sp.Integer):
        return int(o)
    if isinstance(o, sp.Float):
        return float(o)
    if isinstance(o, complex):
        return str(o)
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, sp.MatrixBase):
        return [[str(c) for c in row] for row in o.tolist()]
    if isinstance(o, dict):
        return {str(k): to_jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [to_jsonable(v) for v in o]
    return str(o)


@dataclass
class Tool:
    spec: ToolSpec
    handler: Callable[[dict], Any]


MATRIX = {"type": "array", "items": {"type": "array", "items": {"type": "number"}}}


def _tool(name, desc, props, required, fn) -> Tool:
    return Tool(ToolSpec(name, desc, {"type": "object", "properties": props, "required": required}), fn)


S = {"type": "string"}
N = {"type": "number"}
TOOLS: list[Tool] = [
    _tool("math_determinant", "Exact determinant of a square matrix.", {"matrix": MATRIX}, ["matrix"], lambda a: la.determinant(a["matrix"])),
    _tool("math_inverse", "Exact inverse of a square matrix (adjugate method).", {"matrix": MATRIX}, ["matrix"], lambda a: la.inverse(a["matrix"])),
    _tool("math_rank", "Matrix rank via row echelon form with the elementary row operations used.", {"matrix": MATRIX}, ["matrix"], lambda a: la.rank(a["matrix"])),
    _tool("math_solve_linear", "Solve A x = b; reports unique, inconsistent or infinitely many solutions.", {"A": MATRIX, "b": {"type": "array", "items": N}}, ["A", "b"], lambda a: la.solve_linear(a["A"], a["b"])),
    _tool("math_differentiate", "Symbolic derivative. Use ^ for powers and sin(x), exp(x), etc.", {"expr": S, "var": S}, ["expr"], lambda a: ca.differentiate(a["expr"], a.get("var", "x"))),
    _tool("math_integrate", "Indefinite integral, or definite if lo and hi are given (cross-checked numerically).", {"expr": S, "var": S, "lo": S, "hi": S}, ["expr"], lambda a: ca.integrate(a["expr"], a.get("var", "x"), a.get("lo"), a.get("hi"))),
    _tool("math_limit", "Symbolic limit of expr as var -> point (point may be oo).", {"expr": S, "var": S, "point": S}, ["expr", "var", "point"], lambda a: ca.limit(a["expr"], a["var"], a["point"])),
    _tool("math_solve_ode", "Solve an ODE written as expression = 0 using f(x), e.g. 'diff(f(x),x,2)+f(x)'.", {"expr": S}, ["expr"], lambda a: ca.solve_ode(a["expr"])),
    _tool("math_laplace", "Laplace transform of an expression in t.", {"expr": S}, ["expr"], lambda a: ca.laplace(a["expr"])),
    _tool("math_inverse_laplace", "Inverse Laplace transform of an expression in s.", {"expr": S}, ["expr"], lambda a: ca.inverse_laplace(a["expr"])),
    _tool("math_transfer_function", "Poles, zeros and DC gain from numerator/denominator coefficients (highest power first).", {"num": {"type": "array", "items": N}, "den": {"type": "array", "items": N}}, ["num", "den"], lambda a: ca.transfer_function(a["num"], a["den"])),
    _tool("circuit_nodal_dc", "DC nodal analysis. Node 0 is ground. resistors: [[nodeA,nodeB,ohms]]. current_sources: [[from,to,amps]].", {"n_nodes": {"type": "integer"}, "resistors": MATRIX, "current_sources": MATRIX}, ["n_nodes", "resistors", "current_sources"],
          lambda a: ci.nodal_dc(int(a["n_nodes"]), [(int(r[0]), int(r[1]), float(r[2])) for r in a["resistors"]], [(int(c[0]), int(c[1]), float(c[2])) for c in a["current_sources"]])),
    _tool("circuit_series_rlc", "Series RLC impedance (ohm, H, F, Hz).", {"R": N, "L": N, "C": N, "f": N}, ["R", "L", "C", "f"], lambda a: ci.series_rlc_impedance(a["R"], a["L"], a["C"], a["f"])),
    _tool("opamp_inverting", "Ideal inverting op-amp stage.", {"Rf": N, "Rin": N, "vin": N}, ["Rf", "Rin", "vin"], lambda a: ci.opamp_inverting(a["Rf"], a["Rin"], a["vin"])),
    _tool("opamp_noninverting", "Ideal non-inverting op-amp stage.", {"Rf": N, "Rg": N, "vin": N}, ["Rf", "Rg", "vin"], lambda a: ci.opamp_noninverting(a["Rf"], a["Rg"], a["vin"])),
]


class ToolRegistry:
    def __init__(self, tools: list[Tool] | None = None):
        self._tools = {t.spec.name: t for t in (TOOLS if tools is None else tools)}

    @property
    def specs(self) -> list[ToolSpec]:
        return [t.spec for t in self._tools.values()]

    def execute(self, name: str, arguments: dict) -> tuple[str, bool]:
        """Returns (json_text, is_error). Tool errors are reported to the model, never raised."""
        tool = self._tools.get(name)
        if tool is None:
            return json.dumps({"error": f"Unknown tool '{name}'"}), True
        try:
            return json.dumps(to_jsonable(tool.handler(arguments or {}))), False
        except Exception as e:  # math errors are informative inputs for the model
            return json.dumps({"error": f"{type(e).__name__}: {str(e)[:300]}"}), True
