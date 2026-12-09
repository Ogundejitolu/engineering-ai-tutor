"""Benchmarks with reference answers computed by hand / independent method."""
import math
import numpy as np
import pytest
import sympy as sp
from app.math_engine import linear_algebra as la, calculus as ca, circuits as ci


def test_det_3x3():
    r = la.determinant([[2, 0, 1], [1, 3, 2], [1, 1, 1]])
    assert r["answer"] == 2 * (3 - 2) - 0 + 1 * (1 - 3)  # = 0 by hand
    assert r["verification"]["agrees"]


def test_det_nonsquare_rejected():
    with pytest.raises(ValueError):
        la.determinant([[1, 2, 3], [4, 5, 6]])


def test_inverse_2x2():
    r = la.inverse([[4, 7], [2, 6]])  # det=10, inv = 1/10 [[6,-7],[-2,4]]
    assert r["answer"] == sp.Matrix([[sp.Rational(3, 5), sp.Rational(-7, 10)], [sp.Rational(-1, 5), sp.Rational(2, 5)]])
    assert r["verification"]["A*A^-1 == I"]


def test_inverse_singular():
    with pytest.raises(ValueError):
        la.inverse([[1, 2], [2, 4]])


def test_rank_echelon():
    r = la.rank([[1, 2, 3], [2, 4, 6], [1, 0, 1]])  # row2 = 2*row1 -> rank 2
    assert r["answer"] == 2 and r["verification"]["agrees"]
    assert r["steps"]


def test_solve_unique():
    r = la.solve_linear([[2, 1], [1, 3]], [5, 10])  # x=1, y=3
    assert r["status"] == "unique" and list(r["answer"]) == [1, 3]


def test_solve_inconsistent():
    assert la.solve_linear([[1, 1], [1, 1]], [1, 2])["status"] == "inconsistent"


def test_solve_infinite():
    assert la.solve_linear([[1, 1], [2, 2]], [1, 2])["status"] == "infinitely_many"


def test_diff():
    x = sp.Symbol("x")
    ref = 3 * x**2 * sp.sin(x) + x**3 * sp.cos(x)
    assert sp.simplify(ca.differentiate("x^3*sin(x)")["answer"] - ref) == 0


def test_definite_integral():
    r = ca.integrate("x^2", "x", 0, 3)  # 9
    assert r["answer"] == 9 and r["verification"]["agrees"]


def test_limit_sinx_over_x():
    assert ca.limit("sin(x)/x", "x", 0)["answer"] == 1


def test_ode_harmonic():
    r = ca.solve_ode("f(x).diff(x,2) + f(x)")
    assert r["verification"]["substituted_back"]


def test_complex():
    r = ca.complex_ops(3 + 4j, 1 - 2j)
    assert r["product"] == 11 - 2j and math.isclose(r["polar_z1"][0], 5)


def test_laplace_exp():
    assert sp.simplify(ca.laplace("exp(-2*t)")["answer"] - 1 / (ca.s + 2)) == 0


def test_transfer_function():
    r = ca.transfer_function([1], [1, 3, 2])  # poles -1, -2 ; dc gain 0.5
    assert sorted(np.real(r["poles"])) == pytest.approx([-2, -1]) and r["dc_gain"] == 0.5


def test_parser_rejects_injection():
    with pytest.raises(ValueError):
        ca.parse("__import__('os').system('ls')")


def test_nodal_divider():
    # 1 A into node1; R1 node1-node2 = 1k; R2 node2-gnd = 1k; node1 also 1k to gnd
    r = ci.nodal_dc(2, [(1, 2, 1000), (2, 0, 1000), (1, 0, 1000)], [(0, 1, 1e-3)])
    # Node1 sees 1k || (1k+1k)=666.67 ohm -> V1=0.6667 V ; V2 = V1/2
    assert r["voltages"] == pytest.approx([2 / 3, 1 / 3])


def test_nodal_floating_rejected():
    with pytest.raises(ValueError):
        ci.nodal_dc(2, [(1, 2, 1000)], [(0, 1, 1e-3)])


def test_series_rlc_resonance():
    r = ci.series_rlc_impedance(10, 1e-3, 1e-6, 5032.92)
    assert r["magnitude_ohm"] == pytest.approx(10, rel=1e-2) and r["resonant_hz"] == pytest.approx(5032.9, rel=1e-3)


def test_opamps():
    assert ci.opamp_inverting(10e3, 1e3, 0.5)["vout"] == pytest.approx(-5.0)
    assert ci.opamp_noninverting(9e3, 1e3, 0.5)["vout"] == pytest.approx(5.0)
