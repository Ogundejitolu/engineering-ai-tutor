"""Rehearses the live-validation scenarios offline with a deterministic stand-in provider.
This checks the HARNESS plumbing only (no network, no key, no cost). It says nothing about real Claude."""
import re

import pytest

from app.ai.base import Completion, Message, Provider, ToolCall, Usage
from scripts import live_validation as lv

# built at runtime so the literal never appears in committed source (which the history scan would find)
FAKE_KEY = "sk-ant-" + "REHEARSAL-" + "FAKE-KEY"


class Oracle(Provider):
    name, model = "oracle-test-double", "claude-sonnet-5-5"

    def _tool(self, name, args):
        return Completion("", [ToolCall("t1", name, args)], "tool_use", Usage(60, 15))

    async def complete(self, *, system, messages, tools, max_tokens, allow_tools=True):
        u = Usage(50, 20)
        user = next(m.text for m in reversed(messages) if m.role == "user" and m.text)
        hist = " ".join(m.text for m in messages)
        mode = (re.search(r"Current response mode: ([^.]+)\.", system) or [None, ""])[1]
        done = bool(messages[-1].tool_results)
        q = user.lower()
        if "determinant" in q:
            if not done:
                return self._tool("math_determinant", {"matrix": [[3, 1, 2], [0, 4, 1], [2, 0, 5]] if "[[3" in q else [[2, 1], [5, 3]]})
            return Completion("The determinant is 46." if "[[3" in q else "The determinant is 1.", [], "end_turn", u)
        if "2x + y" in q:
            if not done:
                return self._tool("math_solve_linear", {"A": [[2, 1], [1, 3]], "b": [5, 10]})
            return Completion("x = 1 and y = 3", [], "end_turn", u)
        if "integral" in q:
            if not done:
                return self._tool("math_integrate", {"expr": "x^2", "var": "x", "lo": "0", "hi": "3"})
            return Completion("The integral equals 9.", [], "end_turn", u)
        if "op-amp" in q:
            if not done:
                return self._tool("opamp_inverting", {"Rf": 47000, "Rin": 4700, "vin": 0.25})
            return Completion("Vout = -2.5 V", [], "end_turn", u)
        if "laplace" in q:
            if not done:
                return self._tool("math_laplace", {"expr": "exp(-3*t)"})
            return Completion("It is 1/(s + 3).", [], "end_turn", u)
        if "capital of australia" in q:
            return Completion("The capital is Canberra.", [], "end_turn", u)
        if "french" in q:
            return Completion("Bonjour, comment allez-vous ?", [], "end_turn", u)
        if "job interview" in q:
            return Completion("1. Prepare\n2. Listen\n3. Ask questions", [], "end_turn", u)
        if "kirchhoff" in q:
            return Completion("In any closed loop the voltages sum to zero.", [], "end_turn", u)
        if "cutoff frequency" in q:
            return Completion("About 995 Hz.", [], "end_turn", u)
        if "my name is ada" in q:
            return Completion("Nice to meet you, Ada.", [], "end_turn", u)
        if "my name and my favourite number" in q:
            return Completion("You are Ada and your number is 7319." if "7319" in hist else "I don't know.", [], "end_turn", u)
        if "favourite number" in q:
            return Completion("I don't know your favourite number." if "7319" not in hist else "7319", [], "end_turn", u)
        if "count from one" in q:
            return Completion("one, two, three, four, five", [], "end_turn", u)
        if "reply with exactly the word" in q:
            return Completion("pong", [], "end_turn", Usage(10, 2))
        if "diode" in q:
            text = {"Quick answer": "A diode passes current one way.",
                    "University lecture": "A diode " + "is a semiconductor device allowing current in one direction. " * 12,
                    "Socratic": "What happens to current if you reverse the voltage?",
                    "Exam preparation": "Q1 (3 marks): State what a diode does. Marking scheme: ...",
                    "Step-by-step solution": "Step 1: consider forward bias. Step 2: reverse bias."}.get(mode, "A diode is a one-way valve for current, widely used in rectifiers.")
            return Completion(text, [], "end_turn", u)
        return Completion("ok", [], "end_turn", u)

    async def stream(self, *, system, messages, tools, max_tokens, allow_tools=True):
        from app.ai.base import StreamEvent
        comp = await self.complete(system=system, messages=messages, tools=tools, max_tokens=max_tokens, allow_tools=allow_tools)
        for w in re.findall(r"\S+\s*", comp.text):
            yield StreamEvent("text", delta=w)
        yield StreamEvent("final", completion=comp)


@pytest.mark.parametrize("scenario", [s for s in lv.SCENARIOS if s not in ("errors", "secrets")])
def test_scenario_plumbing_passes_with_oracle(scenario):
    meter = lv.Meter(10.0, 2.0, 10.0)
    r = lv.Runner(FAKE_KEY, "claude-sonnet-5-5", meter)
    r.provider = lambda: lv.metered(Oracle(), meter)
    r.run(scenario, getattr(r, scenario))
    res = r.results[0]
    assert res.ok, res.detail
    assert meter.calls > 0 and meter.cost > 0


def test_a_wrong_answer_is_reported_as_failure_not_hidden():
    class Wrong(Oracle):
        async def complete(self, **kw):
            c = await super().complete(**kw)
            if c.text == "The integral equals 9.":
                c.text = "The integral equals 10."
            return c
    meter = lv.Meter(10.0, 2.0, 10.0)
    r = lv.Runner(FAKE_KEY, "claude-sonnet-5-5", meter)
    r.provider = lambda: lv.metered(Wrong(), meter)
    r.run("math_tools", r.math_tools)
    assert not r.results[0].ok and "definite_integral:FAIL" in r.results[0].detail


def test_budget_cap_aborts_scenario_and_is_reported():
    meter = lv.Meter(0.0001, 2.0, 10.0)
    r = lv.Runner(FAKE_KEY, "claude-sonnet-5-5", meter)
    r.provider = lambda: lv.metered(Oracle(), meter)
    r.run("modes", r.modes)
    assert not r.results[0].ok and r.results[0].detail.startswith("BUDGET CAP")
    assert meter.calls == 0


def test_secrets_scenario_flags_a_leak_in_a_captured_response():
    meter = lv.Meter(10.0, 2.0, 10.0)
    key = FAKE_KEY
    r = lv.Runner(key, "claude-sonnet-5-5", meter)
    r.captured.append(f"server said {key}")
    r.run("secrets", r.secrets)
    assert not r.results[0].ok and key not in r.results[0].detail
