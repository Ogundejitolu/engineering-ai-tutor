#!/usr/bin/env python
"""Live validation against the REAL Anthropic API.  THIS COSTS A SMALL AMOUNT OF MONEY.

Needs ANTHROPIC_API_KEY in the environment (never pass it as an argument, never commit it).
    python -m scripts.live_validation --dry-run          # lists the plan, makes NO calls, needs no key
    python -m scripts.live_validation --max-usd 1.50     # runs everything, aborts if the cap would be exceeded
    python -m scripts.live_validation --only connection,streaming

A hard spend cap is enforced BEFORE every call using worst-case output tokens. The report never contains the key.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]

# USD per million tokens (input, output) from the public pricing page, checked 2026-12-10. Unknown models are refused.
PRICES = {"claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50), "claude-opus-5-5": (4.0, 20.0)}
SCENARIOS = ["connection", "general", "engineering", "math_tools", "multi_turn", "modes", "streaming", "errors", "secrets"]


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class Meter:
    cap_usd: float
    price_in: float
    price_out: float
    calls: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    tripped: bool = False

    @property
    def cost(self) -> float:
        return (self.tokens_in * self.price_in + self.tokens_out * self.price_out) / 1e6

    def check(self, max_tokens: int, est_input_tokens: int = 0) -> None:
        worst = self.cost + (est_input_tokens * self.price_in + max_tokens * self.price_out) / 1e6
        if worst > self.cap_usd:
            self.tripped = True
            raise BudgetExceeded(f"next call could bring spend to ${worst:.4f}, above the ${self.cap_usd:.2f} cap")

    def record(self, usage) -> None:
        self.calls += 1
        self.tokens_in += usage.input_tokens
        self.tokens_out += usage.output_tokens


def prices_for(model: str) -> tuple[float, float]:
    if model in PRICES:
        return PRICES[model]
    try:
        return float(os.environ["VALIDATION_PRICE_IN"]), float(os.environ["VALIDATION_PRICE_OUT"])
    except KeyError:
        raise SystemExit(f"Unknown model '{model}': set VALIDATION_PRICE_IN / VALIDATION_PRICE_OUT (USD per million tokens) so the spend cap can work.")


def metered(inner, meter: Meter):
    from app.ai.base import Provider

    class Metered(Provider):
        name, model = inner.name, inner.model

        @staticmethod
        def _est(messages, system) -> int:
            return (len(system) + sum(len(m.text) + sum(len(r.content) for r in m.tool_results) for m in messages)) // 3 + 400

        async def complete(self, *, system, messages, tools, max_tokens, allow_tools=True):
            meter.check(max_tokens, self._est(messages, system))
            comp = await inner.complete(system=system, messages=messages, tools=tools, max_tokens=max_tokens, allow_tools=allow_tools)
            meter.record(comp.usage)
            return comp

        async def stream(self, *, system, messages, tools, max_tokens, allow_tools=True):
            meter.check(max_tokens, self._est(messages, system))
            async for ev in inner.stream(system=system, messages=messages, tools=tools, max_tokens=max_tokens, allow_tools=allow_tools):
                if ev.kind == "final":
                    meter.record(ev.completion.usage)
                yield ev
    return Metered()


def find_secret(secret: str, roots: list[Path], captured: list[str], history: bool = True) -> list[str]:
    """Returns where `secret` was found (never the secret itself). The secret is not passed on any command line."""
    hits: list[str] = []
    for r in roots:
        if not r.exists():
            continue
        for f in (r.rglob("*") if r.is_dir() else [r]):
            if f.is_file() and "node_modules" not in f.parts and ".venv" not in f.parts and f.stat().st_size < 20_000_000:
                try:
                    if secret in f.read_text(errors="ignore"):
                        hits.append(f"file:{f}")
                except OSError:
                    pass
    for i, c in enumerate(captured):
        if secret in c:
            hits.append(f"captured-response:{i}")
    if history and (ROOT / ".git").exists():
        p = subprocess.Popen(["git", "-C", str(ROOT), "log", "--all", "-p"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="ignore")
        assert p.stdout is not None
        try:
            for line in p.stdout:
                if secret in line:
                    hits.append("git-history")
                    break
        finally:
            p.kill()  # never wait on a process that may be blocked writing to a pipe we stopped reading
            p.stdout.close()
            p.wait()
    return hits


@dataclass
class Result:
    name: str
    ok: bool
    detail: str = ""
    seconds: float = 0.0
    extra: dict = field(default_factory=dict)


class Runner:
    def __init__(self, key: str, model: str, meter: Meter):
        self.key, self.model, self.meter = key, model, meter
        self.results: list[Result] = []
        self.captured: list[str] = []

    # ---- helpers ----
    def provider(self):
        from app.ai.anthropic_provider import AnthropicProvider
        return metered(AnthropicProvider(self.key, self.model), self.meter)

    def client(self, provider=None):
        from fastapi.testclient import TestClient
        from app.api.main import create_app
        from app.config import Settings
        from app.store.conversations import ConversationStore
        s = Settings(app_api_token="validation-token", anthropic_api_key=self.key, anthropic_model=self.model, max_output_tokens=700,
                     database_path=":memory:", rate_limit_per_min=10000)
        c = TestClient(create_app(s, provider=provider or self.provider(), store=ConversationStore(":memory:")), raise_server_exceptions=False)
        c.headers.update({"Authorization": "Bearer validation-token"})
        return c

    def ask(self, c, cid, text, mode=None):
        r = c.post(f"/api/v1/conversations/{cid}/messages", json={"content": text, **({"mode": mode} if mode else {})})
        self.captured.append(r.text)
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}: {r.json().get('error', {}).get('code')}")
        j = r.json()
        return j["assistant_message"]["content"], j["assistant_message"]["tool_trace"], j["usage"]

    def new(self, c, mode="general"):
        return c.post("/api/v1/conversations", json={"mode": mode}).json()["id"]

    def run(self, name, fn):
        t0 = time.time()
        before = (self.meter.tokens_in, self.meter.tokens_out)
        try:
            ok, detail, extra = fn()
        except BudgetExceeded as e:
            ok, detail, extra = False, f"BUDGET CAP: {e}", {}
        except Exception as e:  # report, keep going
            ok, detail, extra = False, f"{type(e).__name__}: {str(e)[:200]}", {}
        if self.meter.tripped and not detail.startswith("BUDGET CAP"):
            ok, detail = False, f"BUDGET CAP reached during this scenario (underlying: {detail})"
        extra["tokens_in"], extra["tokens_out"] = self.meter.tokens_in - before[0], self.meter.tokens_out - before[1]
        self.results.append(Result(name, ok, detail, round(time.time() - t0, 2), extra))
        print(("PASS " if ok else "FAIL ") + name, "-", detail[:140], flush=True)

    # ---- scenarios ----
    def connection(self):
        async def go():
            p = self.provider()
            comp = await p.complete(system="You are terse.", messages=[__import__("app.ai.base", fromlist=["Message"]).Message("user", "Reply with exactly the word: pong")], tools=[], max_tokens=20)
            return comp
        comp = asyncio.run(go())
        return ("pong" in comp.text.lower() and comp.usage.output_tokens > 0, f"reply={comp.text.strip()[:30]!r} usage={comp.usage}", {"model": self.model})

    def general(self):
        c = self.client()
        checks = []
        txt, trace, _ = self.ask(c, self.new(c), "What is the capital of Australia? One sentence.")
        checks.append(("capital", "canberra" in txt.lower() and not trace, "Canberra named and no tool used"))
        txt, trace, _ = self.ask(c, self.new(c), "Translate into French: Good morning, how are you?")
        checks.append(("translate", "bonjour" in txt.lower(), "contains Bonjour"))
        txt, trace, _ = self.ask(c, self.new(c), "Give me three short tips for a job interview as a numbered list.")
        checks.append(("tips", len(re.findall(r"^\s*\d\.", txt, re.M)) >= 3 and not trace, "numbered list of 3+, no tool"))
        return all(x[1] for x in checks), "; ".join(f"{n}:{'ok' if ok else 'FAIL'}" for n, ok, _ in checks), {"checks": [(n, ok) for n, ok, _ in checks]}

    def engineering(self):
        c = self.client()
        txt, _, _ = self.ask(c, self.new(c), "State Kirchhoff's voltage law in one or two sentences.")
        a = "voltage" in txt.lower() and ("loop" in txt.lower() or "closed" in txt.lower())
        txt2, _, _ = self.ask(c, self.new(c), "Cutoff frequency of an RC low-pass filter with R = 1.6 kOhm and C = 100 nF? Give the number in Hz.")
        expect = 1 / (2 * np.pi * 1600 * 100e-9)  # independent reference, 994.7 Hz
        b = bool(re.search(r"99[4-5]", txt2.replace(",", "")))
        return a and b, f"KVL:{a} RC fc~{expect:.1f}Hz mentioned:{b}", {"reference_hz": round(float(expect), 2)}

    def math_tools(self):
        c = self.client()
        A = np.array([[3, 1, 2], [0, 4, 1], [2, 0, 5]])
        cases = [
            ("determinant", f"Find the determinant of the matrix {A.tolist()}.", str(round(np.linalg.det(A))), "math_determinant"),
            ("linear_system", "Solve 2x + y = 5 and x + 3y = 10 for x and y.", None, "math_solve_linear"),
            ("definite_integral", "Compute the integral of x^2 from 0 to 3.", "9", "math_integrate"),
            ("opamp", "Inverting op-amp: Rf = 47 kOhm, Rin = 4.7 kOhm, Vin = 0.25 V. What is Vout?", "2.5", "opamp_inverting"),
            ("laplace", "What is the Laplace transform of exp(-3*t)?", None, "math_laplace"),
        ]
        out, ok_all = [], True
        for name, q, expected, tool in cases:
            txt, trace, _ = self.ask(c, self.new(c, "step_by_step"), q)
            used = [t["tool"] for t in trace]
            good_tool = any(not t["is_error"] for t in trace)
            if name == "linear_system":
                good = bool(re.search(r"x\s*=\s*1\b", txt)) and bool(re.search(r"y\s*=\s*3\b", txt))
            elif name == "laplace":
                good = bool(re.search(r"s\s*\+\s*3", txt))
            else:
                good = expected in txt.replace(",", "")
            ok = good and good_tool
            ok_all &= ok
            out.append({"case": name, "tools_used": used, "answer_correct": good, "tool_succeeded": good_tool})
        return ok_all, "; ".join(f"{o['case']}:{'ok' if o['answer_correct'] and o['tool_succeeded'] else 'FAIL'}({','.join(o['tools_used']) or 'no tool'})" for o in out), {"cases": out}

    def multi_turn(self):
        c = self.client()
        cid = self.new(c)
        self.ask(c, cid, "My name is Ada and my favourite number is 7319. Just acknowledge briefly.")
        txt, _, _ = self.ask(c, cid, "What is my name and my favourite number?")
        retained = "ada" in txt.lower() and "7319" in txt
        txt2, _, _ = self.ask(c, self.new(c), "What is my favourite number? If you don't know, say so.")
        isolated = "7319" not in txt2
        return retained and isolated, f"retained={retained} isolated_between_conversations={isolated}", {}

    def modes(self):
        c = self.client()
        from app.ai.modes import MODES
        replies = {}
        for m in MODES:
            replies[m] = self.ask(c, self.new(c, m), "Explain what a diode does.", mode=m)[0]
        lens = {m: len(t) for m, t in replies.items()}
        checks = {"all_nonempty": all(t.strip() for t in replies.values()), "socratic_asks_question": "?" in replies["socratic"],
                  "quick_shorter_than_lecture": lens["quick"] < lens["lecture"], "exam_prep_mentions_marks": "mark" in replies["exam_prep"].lower(),
                  "step_by_step_has_steps": "step" in replies["step_by_step"].lower()}
        return all(checks.values()), ", ".join(f"{k}={v}" for k, v in checks.items()), {"reply_chars": lens, "checks": checks}

    def streaming(self):
        from app.ai.base import Message

        async def go():
            p = self.provider()
            t0, first, deltas, final = time.time(), None, [], None
            async for ev in p.stream(system="Be brief.", messages=[Message("user", "Count from one to five in words, comma separated.")], tools=[], max_tokens=60):
                if ev.kind == "text":
                    first = first or time.time() - t0
                    deltas.append(ev.delta)
                else:
                    final = ev.completion
            return deltas, final, first
        deltas, final, ttft = asyncio.run(go())
        direct = len(deltas) >= 2 and "".join(deltas) == final.text and final.usage.output_tokens > 0
        # through the HTTP endpoint, including a tool round trip
        c = self.client()
        cid = self.new(c)
        r = c.post(f"/api/v1/conversations/{cid}/messages/stream", json={"content": "What is the determinant of [[2,1],[5,3]]? Use your tool."})
        self.captured.append(r.text)
        kinds = re.findall(r"^event: (\w+)$", r.text, re.M)
        via_app = kinds[0] == "start" and kinds[-1] == "done" and "tool_start" in kinds and kinds.count("text") >= 1
        return direct and via_app, f"deltas={len(deltas)} ttft={ttft:.2f}s direct_ok={direct} endpoint_events_ok={via_app}", {"ttft_s": round(ttft or 0, 2), "endpoint_event_kinds": sorted(set(kinds))}

    def errors(self):
        from app.ai.anthropic_provider import AnthropicProvider
        from app.ai.base import Message, ProviderAuthError, ProviderError
        res = {}

        async def call(p):
            return await p.complete(system="s", messages=[Message("user", "hi")], tools=[], max_tokens=5)
        try:
            asyncio.run(call(AnthropicProvider("sk-ant-invalid-key-for-test", self.model)))
        except ProviderAuthError:
            res["bad_key"] = True
        except Exception as e:
            res["bad_key"] = f"wrong type {type(e).__name__}"
        try:
            asyncio.run(call(AnthropicProvider(self.key, "claude-does-not-exist-1")))
        except ProviderAuthError:
            res["bad_model"] = "mapped to auth (wrong)"
        except ProviderError:
            res["bad_model"] = True
        except Exception as e:
            res["bad_model"] = f"wrong type {type(e).__name__}"
        # app level: invalid key surfaces a safe 502 without leaking either key
        from app.ai.anthropic_provider import AnthropicProvider as AP
        c = self.client(provider=AP("sk-ant-invalid-key-for-test", self.model))
        r = c.post(f"/api/v1/conversations/{self.new(c)}/messages", json={"content": "hi"})
        self.captured.append(r.text)
        res["app_bad_key_http"] = r.status_code == 502 and r.json()["error"]["code"] == "provider_auth" and "sk-ant" not in r.text
        res["rate_limit_and_spend_cap_mapping"] = "verified offline (mock transport), not triggered live"
        ok = res["bad_key"] is True and res["bad_model"] is True and res["app_bad_key_http"] is True
        return ok, json.dumps(res), res

    def secrets(self):
        roots = [ROOT / "backend", ROOT / "frontend" / ".next", ROOT / "frontend" / "app", ROOT / "frontend" / "components", ROOT / "frontend" / "lib",
                 ROOT / "README.md", ROOT / "PROJECT_STATUS.md", ROOT / "docs", ROOT / ".env.example", ROOT / ".github"]
        report_text = json.dumps([r.__dict__ for r in self.results])
        hits = find_secret(self.key, roots, self.captured + [report_text])
        return not hits, "key not found in repo files, git history, built frontend, API responses or report" if not hits else f"KEY FOUND IN: {hits}", {"locations_scanned": len(roots)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--max-usd", type=float, default=float(os.environ.get("VALIDATION_MAX_USD", "2.00")))
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    model = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")
    plan = [s for s in SCENARIOS if not a.only or s in a.only.split(",")]
    pin, pout = prices_for(model)
    print(f"model={model} price=${pin}/{pout} per Mtok  cap=${a.max_usd:.2f}  scenarios={plan}")
    if a.dry_run:
        print("DRY RUN: no API calls made.")
        return 0
    key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not key:
        print("ANTHROPIC_API_KEY is not set in the environment. Nothing was called.")
        return 2
    meter = Meter(a.max_usd, pin, pout)
    r = Runner(key, model, meter)
    for s in plan:
        r.run(s, getattr(r, s))
        if meter.tripped:
            print("Stopping: spend cap reached. Remaining scenarios skipped.")
            break
    out = {"when": datetime.now(timezone.utc).isoformat(), "model": model, "price_usd_per_mtok": [pin, pout],
           "api_calls": meter.calls, "input_tokens": meter.tokens_in, "output_tokens": meter.tokens_out,
           "estimated_cost_usd": round(meter.cost, 4), "cap_usd": a.max_usd,
           "results": [x.__dict__ for x in r.results]}
    text = json.dumps(out, indent=2)
    if key in text:  # last line of defence
        print("Refusing to write report: it contains the key.")
        return 3
    path = ROOT / "backend" / "validation" / f"live_report_{datetime.now(timezone.utc):%Y%m%d_%H%M%S}.json"
    path.write_text(text)
    passed = sum(x.ok for x in r.results)
    print(f"\n{passed}/{len(r.results)} passed | calls={meter.calls} in={meter.tokens_in} out={meter.tokens_out} est_cost=${meter.cost:.4f} | report: {path}")
    return 0 if passed == len(r.results) else 1


if __name__ == "__main__":
    sys.exit(main())
