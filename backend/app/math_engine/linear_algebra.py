"""Linear algebra with worked steps and independent numeric verification."""
from __future__ import annotations

import numpy as np
import sympy as sp


def _mat(rows) -> sp.Matrix:
    return sp.Matrix(rows)


def _np(m: sp.Matrix) -> np.ndarray:
    return np.array(m.tolist(), dtype=float)


def determinant(rows) -> dict:
    m = _mat(rows)
    if m.rows != m.cols:
        raise ValueError("Determinant requires a square matrix.")
    value = m.det()
    check = float(np.linalg.det(_np(m)))
    return {
        "method": "Cofactor/LU expansion (SymPy exact); verified with NumPy LU",
        "answer": value,
        "verification": {"numpy": check, "agrees": abs(float(value) - check) < 1e-8 * max(1, abs(check))},
    }


def inverse(rows) -> dict:
    m = _mat(rows)
    if m.rows != m.cols:
        raise ValueError("Inverse requires a square matrix.")
    d = m.det()
    if d == 0:
        raise ValueError("Matrix is singular (det = 0); no inverse exists.")
    inv = m.inv()
    ok = (m * inv) == sp.eye(m.rows)
    return {
        "method": "Adjugate: A^-1 = adj(A)/det(A)",
        "steps": [f"det(A) = {d}", f"adj(A) = {m.adjugate().tolist()}"],
        "answer": inv,
        "verification": {"A*A^-1 == I": bool(ok)},
    }


def echelon_steps(rows) -> dict:
    """Row-reduce recording each elementary row operation (Gaussian elimination)."""
    m = _mat(rows).copy()
    steps: list[str] = []
    r = 0
    for c in range(m.cols):
        if r >= m.rows:
            break
        piv = next((i for i in range(r, m.rows) if m[i, c] != 0), None)
        if piv is None:
            continue
        if piv != r:
            m.row_swap(r, piv)
            steps.append(f"R{r+1} <-> R{piv+1}")
        for i in range(r + 1, m.rows):
            if m[i, c] != 0:
                f = sp.nsimplify(m[i, c] / m[r, c])
                m[i, :] = m[i, :] - f * m[r, :]
                steps.append(f"R{i+1} <- R{i+1} - ({f})*R{r+1}")
        r += 1
    return {"echelon_form": m, "steps": steps, "rank": r}


def rank(rows) -> dict:
    m = _mat(rows)
    e = echelon_steps(rows)
    sym = m.rank()
    num = int(np.linalg.matrix_rank(_np(m)))
    return {
        "method": "Row echelon form: rank = number of non-zero rows",
        "steps": e["steps"],
        "echelon_form": e["echelon_form"],
        "answer": e["rank"],
        "verification": {"sympy": sym, "numpy": num, "agrees": e["rank"] == sym == num},
    }


def solve_linear(A_rows, b) -> dict:
    A, bb = _mat(A_rows), sp.Matrix(b)
    n = A.cols
    aug_rank, coef_rank = A.row_join(bb).rank(), A.rank()
    if coef_rank != aug_rank:
        return {"answer": None, "status": "inconsistent", "method": "Rouche-Capelli: rank(A) != rank([A|b])"}
    if coef_rank < n:
        xs = sp.symbols(f"x1:{n+1}")
        sol = sp.linsolve((A, bb), *xs)
        return {"answer": sol, "status": "infinitely_many", "method": "Rouche-Capelli: rank < unknowns"}
    x = A.LUsolve(bb)
    resid = float(np.linalg.norm(_np(A) @ _np(x) - _np(bb)))
    return {
        "answer": x, "status": "unique",
        "method": "LU decomposition (rank(A) = rank([A|b]) = n)",
        "verification": {"residual_norm": resid, "ok": resid < 1e-9},
    }
