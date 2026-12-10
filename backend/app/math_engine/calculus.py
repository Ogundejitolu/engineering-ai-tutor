"""Symbolic calculus, ODEs, complex numbers, Laplace transforms, transfer functions."""
from __future__ import annotations

import re

import sympy as sp
from sympy.parsing.sympy_parser import implicit_multiplication_application, parse_expr, standard_transformations

_TR = standard_transformations + (implicit_multiplication_application,)
x, t, s = sp.symbols("x t s")

_CHARS = re.compile(r"^[A-Za-z0-9\s+\-*/^().,=]*$")  # no underscores, quotes, brackets, semicolons
_IDENT = re.compile(r"[A-Za-z][A-Za-z0-9]*")
_ALLOWED_NAMES = {
    "sin", "cos", "tan", "cot", "sec", "csc", "asin", "acos", "atan", "sinh", "cosh", "tanh",
    "exp", "log", "ln", "sqrt", "pi", "E", "I", "oo", "Abs", "abs", "Heaviside", "DiracDelta",
    "diff", "Derivative", "f", "omega", "alpha", "beta", "theta", "tau",
}


def _guard(expr: str) -> None:
    if not isinstance(expr, str) or not expr.strip() or len(expr) > 500:
        raise ValueError("Expression is empty or too long.")
    if not _CHARS.match(expr):
        raise ValueError("Expression contains disallowed characters.")
    for name in _IDENT.findall(expr):
        # numbers like 2 or 1e3 are not identifiers; allow short symbols (a, k, n, x1) and whitelisted functions
        if name not in _ALLOWED_NAMES and len(name) > 2:
            raise ValueError(f"Name '{name}' is not allowed in expressions.")


def parse(expr: str, extra: dict | None = None) -> sp.Expr:
    """Parse user/model text with a character and identifier whitelist before SymPy sees it."""
    _guard(expr)
    local = {"x": x, "t": t, "s": s, **(extra or {})}
    return parse_expr(expr.replace("^", "**"), transformations=_TR, local_dict=local)


def _sym(name: str) -> sp.Symbol:
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]{0,2}", name or ""):
        raise ValueError("Invalid variable name.")
    return sp.Symbol(name)


def differentiate(expr: str, var: str = "x") -> dict:
    v = _sym(var)
    return {"method": "Symbolic differentiation", "answer": sp.diff(parse(expr, {var: v}), v)}


def integrate(expr: str, var: str = "x", lo=None, hi=None) -> dict:
    v = _sym(var)
    f = parse(expr, {var: v})
    if lo is None:
        return {"method": "Symbolic antiderivative (constant of integration omitted)", "answer": sp.integrate(f, v)}
    lo_e, hi_e = (parse(str(lo)), parse(str(hi)))
    r = sp.integrate(f, (v, lo_e, hi_e))
    from scipy.integrate import quad
    num = quad(sp.lambdify(v, f, "math"), float(lo_e), float(hi_e))[0]
    return {"method": "Definite integral", "answer": r,
            "verification": {"scipy_quad": num, "agrees": abs(float(r) - num) < 1e-6}}


def limit(expr: str, var: str, point) -> dict:
    v = _sym(var)
    return {"method": "Symbolic limit", "answer": sp.limit(parse(expr, {var: v}), v, parse(str(point)))}


def solve_ode(lhs_minus_rhs: str) -> dict:
    """Solve an ODE given as expression = 0 in f(x), e.g. 'diff(f(x),x,2) + f(x)'."""
    f = sp.Function("f")
    expr = parse(lhs_minus_rhs, {"f": f})
    sol = sp.dsolve(expr, f(x))
    ok = sp.checkodesol(expr, sol)[0]
    return {"method": "sympy.dsolve", "answer": sol, "verification": {"substituted_back": bool(ok)}}


def complex_ops(z1: complex, z2: complex) -> dict:
    import cmath
    return {"sum": z1 + z2, "product": z1 * z2, "quotient": z1 / z2, "polar_z1": (abs(z1), cmath.phase(z1))}


def laplace(expr: str) -> dict:
    return {"method": "Laplace transform", "answer": sp.laplace_transform(parse(expr), t, s, noconds=True)}


def inverse_laplace(expr: str) -> dict:
    return {"method": "Inverse Laplace", "answer": sp.inverse_laplace_transform(parse(expr), s, t)}


def transfer_function(num: list[float], den: list[float]) -> dict:
    import numpy as np
    H = sp.Poly(num, s).as_expr() / sp.Poly(den, s).as_expr()
    return {
        "answer": H,
        "poles": np.roots(den).tolist(),
        "zeros": np.roots(num).tolist() if len(num) > 1 else [],
        "dc_gain": float(num[-1] / den[-1]) if den[-1] else None,
    }
