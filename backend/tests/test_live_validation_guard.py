"""Offline tests of the validation harness's safety features. No network, no key, no cost."""
import asyncio
import subprocess
from pathlib import Path

import pytest

from app.ai.base import Completion, Message, Provider, Usage
from scripts import live_validation as lv


def test_meter_blocks_call_that_could_exceed_cap():
    m = lv.Meter(cap_usd=0.01, price_in=2.0, price_out=10.0)
    m.check(max_tokens=500)  # worst case $0.005: allowed
    m.record(Usage(1000, 600))  # actual spend $0.008
    with pytest.raises(lv.BudgetExceeded):
        m.check(max_tokens=500)  # 0.008 + 0.005 > 0.01


def test_metered_provider_refuses_before_calling_inner():
    called = []

    class Inner(Provider):
        name, model = "x", "claude-sonnet-5-5"

        async def complete(self, **kw):
            called.append(1)
            return Completion("hi", [], "end_turn", Usage(5, 5))
    meter = lv.Meter(0.00001, 2.0, 10.0)
    p = lv.metered(Inner(), meter)
    with pytest.raises(lv.BudgetExceeded):
        asyncio.run(p.complete(system="s", messages=[Message("user", "q")], tools=[], max_tokens=1000))
    assert called == [] and meter.calls == 0


def test_metered_records_usage_and_cost():
    class Inner(Provider):
        name, model = "x", "m"

        async def complete(self, **kw):
            return Completion("hi", [], "end_turn", Usage(1_000_000, 100_000))
    meter = lv.Meter(100.0, 2.0, 10.0)
    asyncio.run(lv.metered(Inner(), meter).complete(system="s", messages=[Message("user", "q")], tools=[], max_tokens=10))
    assert meter.calls == 1 and meter.cost == pytest.approx(3.0)


def test_unknown_model_requires_explicit_prices(monkeypatch):
    monkeypatch.delenv("VALIDATION_PRICE_IN", raising=False)
    with pytest.raises(SystemExit):
        lv.prices_for("some-new-model")
    monkeypatch.setenv("VALIDATION_PRICE_IN", "1")
    monkeypatch.setenv("VALIDATION_PRICE_OUT", "5")
    assert lv.prices_for("some-new-model") == (1.0, 5.0)
    assert lv.prices_for("claude-sonnet-5-5") == (2.0, 10.0)


def test_dry_run_needs_no_key_and_makes_no_calls(monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr("sys.argv", ["x", "--dry-run"])
    assert lv.main() == 0
    assert "no API calls made" in capsys.readouterr().out


def test_missing_key_stops_before_any_call(monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr("sys.argv", ["x"])
    assert lv.main() == 2


def test_secret_scanner_finds_planted_key_everywhere_and_reports_clean(tmp_path, monkeypatch):
    key = "sk-ant-api03-" + "PLANTED-TEST-VALUE-1234567890"
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    (repo / "a.txt").write_text("clean")
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "c"], cwd=repo, check=True)
    monkeypatch.setattr(lv, "ROOT", repo)
    assert lv.find_secret(key, [repo], ["response body"]) == []
    (repo / "b.txt").write_text(f"oops {key}")
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "leak"], cwd=repo, check=True)
    (repo / "b.txt").unlink()  # removed from tree but still in history
    hits = lv.find_secret(key, [repo], [f"leaky {key}"])
    assert "git-history" in hits and "captured-response:0" in hits
    assert all(key not in h for h in hits)  # the report never contains the secret itself


@pytest.mark.timeout(30)
def test_history_scan_does_not_deadlock_on_large_output_with_early_hit(tmp_path, monkeypatch):
    """Regression: stopping the read early while git is still writing (>64KB) used to hang forever."""
    key = "sk-ant-api03-" + "EARLY-HIT-TEST-VALUE"
    repo = tmp_path / "r"
    repo.mkdir()
    g = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=repo, check=True, capture_output=True)
    g("init", "-q")
    (repo / "big.txt").write_text("filler line\n" * 60000)  # ~700KB in an OLD commit, printed after the new one
    g("add", "-A"); g("commit", "-qm", "big")
    (repo / "k.txt").write_text(key)
    g("add", "-A"); g("commit", "-qm", "leak")
    monkeypatch.setattr(lv, "ROOT", repo)
    assert lv.find_secret(key, [], [], history=True) == ["git-history"]
