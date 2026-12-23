import datetime as dt
import json

import pytest

from security import gate

TODAY = dt.date(2027, 1, 15)
POLICY = json.loads((gate.ROOT / "policy.json").read_text(encoding="utf-8"))


def run(tmp_path, tool, report, exceptions=()):
    (tmp_path / f"{tool}.json").write_text(json.dumps(report), encoding="utf-8")
    return gate.evaluate(tmp_path, [tool], POLICY, list(exceptions), TODAY)


def trivy(severity, fixed=None):
    vuln = {
        "VulnerabilityID": "CVE-1",
        "PkgName": "lib",
        "InstalledVersion": "1",
        "Severity": severity,
    }
    if fixed:
        vuln["FixedVersion"] = fixed
    return {"Results": [{"Vulnerabilities": [vuln]}, {"Target": "vide"}]}


def exception(**changes):
    return {
        "tool": "trivy-deps",
        "id": "CVE-1",
        "where": "lib",
        "reason": "fonction non utilisee",
        "owner": "hamza",
        "created": "2027-01-01",
        "expires": "2027-02-01",
        **changes,
    }


@pytest.mark.parametrize(
    "severity,blocked", [("CRITICAL", True), ("HIGH", True), ("MEDIUM", False)]
)
def test_threshold(tmp_path, severity, blocked):
    assert run(tmp_path, "trivy-deps", trivy(severity, "2"))["blocked"] is blocked


def test_unfixed_image_vulnerability_is_reported_but_does_not_block(tmp_path):
    result = run(tmp_path, "trivy-image", trivy("CRITICAL"))
    assert not result["blocked"]
    assert result["findings"][0]["status"] == "sans correctif"
    assert run(tmp_path, "trivy-image", trivy("CRITICAL", "2"))["blocked"]


def test_missing_or_broken_report_blocks(tmp_path):
    assert gate.evaluate(tmp_path, ["bandit"], POLICY, [], TODAY)["blocked"]
    (tmp_path / "bandit.json").write_text("pas du json", encoding="utf-8")
    assert gate.evaluate(tmp_path, ["bandit"], POLICY, [], TODAY)["blocked"]
    assert run(tmp_path, "zap", {"site": []})["blocked"]


def test_valid_exception_lets_through(tmp_path):
    result = run(tmp_path, "trivy-deps", trivy("HIGH", "2"), [exception()])
    assert not result["blocked"]
    assert result["findings"][0]["status"] == "exception"


@pytest.mark.parametrize(
    "changes",
    [{"expires": "2027-01-10"}, {"expires": "2027-12-31"}, {"owner": ""}, {"where": "autre"}],
)
def test_bad_exception_does_not_hide_the_finding(tmp_path, changes):
    assert run(tmp_path, "trivy-deps", trivy("HIGH", "2"), [exception(**changes)])["blocked"]


def test_any_secret_blocks_and_is_never_printed(tmp_path):
    leak = {
        "RuleID": "generic-api-key",
        "Description": "cle",
        "File": "a.py",
        "StartLine": 1,
        "Secret": "s3cr3t",
    }
    result = run(tmp_path, "gitleaks", [leak])
    assert result["blocked"]
    assert "s3cr3t" not in json.dumps(result)


def test_zap_risk(tmp_path):
    alert = {"pluginid": "40018", "alert": "SQL Injection", "riskcode": "3", "count": "1"}
    assert run(tmp_path, "zap", {"site": [{"@name": "x", "alerts": [alert]}]})["blocked"]


def test_audit_mode_never_fails(tmp_path):
    (tmp_path / "gitleaks.json").write_text("cassé", encoding="utf-8")
    policy = tmp_path / "p.json"
    base = [
        "--stage",
        "t",
        "--reports",
        str(tmp_path),
        "--tools",
        "gitleaks",
        "--policy",
        str(policy),
    ]
    policy.write_text(json.dumps({**POLICY, "mode": "audit"}), encoding="utf-8")
    assert gate.main(base) == 0
    policy.write_text(json.dumps(POLICY), encoding="utf-8")
    assert gate.main(base) == 1
