"""Symbolic calculus, ODEs, complex numbers, Laplace transforms, transfer functions."""
from __future__ import annotations

import sympy as sp
from sympy.parsing.sympy_parser import parse_expr, standard_transformations, implicit_multiplication_application

_TR = standard_transformations + (implicit_multiplication_application,)
x, t, s = sp.symbols("x t s")


def parse(expr: str) -> sp.Expr:
    """Parse user text safely (no eval of arbitrary code beyond SymPy grammar)."""
    if len(expr) > 500 or any(tok in expr for tok in ("__", "import", "exec", "open(")):
        raise ValueError("Expression rejected.")
    return parse_expr(expr.replace("^", "**"), transformations=_TR, local_dict={"x": x, "t": t, "s": s})


def differentiate(expr: str, var: str = "x") -> dict:
    v = sp.Symbol(var)
    r = sp.diff(parse(expr), v)
    return {"method": "Symbolic differentiation", "answer": r}


def integrate(expr: str, var: str = "x", lo=None, hi=None) -> dict:
    v = sp.Symbol(var)
    f = parse(expr)
    if lo is None:
        return {"method": "Symbolic antiderivative", "answer": sp.integrate(f, v)}
    r = sp.integrate(f, (v, lo, hi))
    from scipy.integrate import quad
    num = quad(sp.lambdify(v, f, "math"), float(lo), float(hi))[0]
    return {"method": "Definite integral", "answer": r,
            "verification": {"scipy_quad": num, "agrees": abs(float(r) - num) < 1e-6}}


def limit(expr: str, var: str, point) -> dict:
    return {"method": "Symbolic limit", "answer": sp.limit(parse(expr), sp.Symbol(var), sp.sympify(point))}


def solve_ode(lhs_minus_rhs: str) -> dict:
    """Solve an ODE written as expression = 0 using f(x) and derivatives, e.g. 'f(x).diff(x,2)+f(x)'."""
    f = sp.Function("f")
    expr = sp.sympify(lhs_minus_rhs, locals={"f": f, "x": x})
    sol = sp.dsolve(expr, f(x))
    ok = sp.simplify(sp.checkodesol(expr, sol)[0]) if True else None
    return {"method": "sympy.dsolve", "answer": sol, "verification": {"substituted_back": bool(ok)}}


def complex_ops(z1: complex, z2: complex) -> dict:
    import cmath
    return {
        "sum": z1 + z2, "product": z1 * z2, "quotient": z1 / z2,
        "polar_z1": (abs(z1), cmath.phase(z1)),
    }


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
