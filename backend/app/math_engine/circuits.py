"""DC nodal analysis, AC impedance, and ideal op-amp configurations."""
from __future__ import annotations

import numpy as np


def nodal_dc(n_nodes: int, resistors: list[tuple[int, int, float]], current_sources: list[tuple[int, int, float]]) -> dict:
    """Node 0 is ground. resistors: (a,b,ohms). current_sources: (from,to,amps) injecting into 'to'."""
    G = np.zeros((n_nodes, n_nodes))
    I = np.zeros(n_nodes)
    for a, b, r in resistors:
        if r <= 0:
            raise ValueError("Resistance must be positive.")
        g = 1.0 / r
        for p, q in ((a, a), (b, b)):
            if p:
                G[p - 1, q - 1] += g
        if a and b:
            G[a - 1, b - 1] -= g
            G[b - 1, a - 1] -= g
    for frm, to, amps in current_sources:
        if to:
            I[to - 1] += amps
        if frm:
            I[frm - 1] -= amps
    if abs(np.linalg.det(G)) < 1e-14:
        raise ValueError("Circuit is singular (floating node or no path to ground).")
    v = np.linalg.solve(G, I)
    return {"method": "Nodal analysis: G v = i (KCL)", "voltages": v.tolist(),
            "verification": {"residual": float(np.linalg.norm(G @ v - I))}}


def series_rlc_impedance(R: float, L: float, C: float, f: float) -> dict:
    w = 2 * np.pi * f
    Z = complex(R, w * L - 1.0 / (w * C))
    return {"Z": Z, "magnitude_ohm": abs(Z), "phase_deg": float(np.degrees(np.angle(Z))),
            "resonant_hz": float(1 / (2 * np.pi * np.sqrt(L * C)))}


def opamp_inverting(Rf: float, Rin: float, vin: float) -> dict:
    return {"gain": -Rf / Rin, "vout": -Rf / Rin * vin, "assumptions": ["ideal op-amp", "no saturation check"]}


def opamp_noninverting(Rf: float, Rg: float, vin: float) -> dict:
    return {"gain": 1 + Rf / Rg, "vout": (1 + Rf / Rg) * vin, "assumptions": ["ideal op-amp", "no saturation check"]}
