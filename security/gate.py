"""Quality gate : lit les rapports des scanners, applique la politique, bloque ou laisse passer.

    python security/gate.py --stage static --reports reports --tools gitleaks bandit semgrep

Un rapport attendu mais absent ou illisible bloque la livraison (fail closed) : un scanner
en panne ne doit jamais etre confondu avec un scanner qui n'a rien trouve.
Codes de sortie : 0 = passe, 1 = bloque.
"""

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent


def finding(rule, severity, where, message, fix=""):
    return {
        "id": str(rule),
        "severity": severity.lower(),
        "where": where,
        "message": " ".join(str(message).split())[:160],
        "fix": fix or "",
    }


def parse_gitleaks(data):
    # Jamais la valeur du secret : le rapport de la gate est public.
    return [
        finding(r["RuleID"], "critical", f"{r['File']}:{r['StartLine']}", r["Description"])
        for r in data
    ]


def parse_bandit(data):
    if data.get("errors"):
        raise ValueError(f"bandit n'a pas pu analyser : {data['errors']}")
    return [
        finding(
            r["test_id"],
            r["issue_severity"],
            f"{r['filename'].removeprefix('./')}:{r['line_number']}",
            r["issue_text"],
        )
        for r in data["results"]
    ]


def parse_semgrep(data):
    levels = {"ERROR": "high", "WARNING": "medium", "INFO": "low"}
    found = []
    for r in data["results"]:
        extra = r["extra"]
        severity = levels.get(extra["severity"], extra["severity"])
        # Les regles de style ou de maintenabilite ne sont pas des vulnerabilites.
        if extra["metadata"].get("category", "security") != "security":
            severity = "info"
        found.append(
            finding(
                r["check_id"].split(".")[-1],
                severity,
                f"{r['path']}:{r['start']['line']}",
                extra["message"],
            )
        )
    return found


def parse_trivy(data):
    return [
        finding(
            v["VulnerabilityID"],
            "info" if v["Severity"] == "UNKNOWN" else v["Severity"],
            f"{v['PkgName']} {v['InstalledVersion']}",
            v.get("Title") or v["VulnerabilityID"],
            v.get("FixedVersion"),
        )
        for result in data.get("Results") or []
        for v in result.get("Vulnerabilities") or []
    ]


def parse_hadolint(data):
    levels = {"error": "high", "warning": "medium", "info": "low", "style": "info"}
    return [
        finding(r["code"], levels[r["level"]], f"{r['file']}:{r['line']}", r["message"])
        for r in data
    ]


def parse_checkov(data):
    # Checkov renvoie un objet par type de fichier, ou un seul objet s'il n'y en a qu'un.
    # Sans compte Prisma, "severity" est vide : on classe alors en "medium".
    blocks = data if isinstance(data, list) else [data]
    return [
        finding(
            r["check_id"],
            r.get("severity") or "medium",
            f"{r['file_path'].lstrip('/')}:{r['file_line_range'][0]}",
            r["check_name"],
        )
        for block in blocks
        for r in block.get("results", {}).get("failed_checks", [])
    ]


def parse_zizmor(data):
    levels = {"Informational": "info", "Unknown": "info"}
    found = []
    for r in data:
        severity = r["determinations"]["severity"]
        spot = next(
            (x for x in r["locations"] if x["symbolic"].get("kind") == "Primary"),
            r["locations"][0],
        )
        path = spot["symbolic"]["key"]["Local"]["verbatim_path"].removeprefix("./")
        line = spot["concrete"]["location"]["start_point"]["row"] + 1
        found.append(
            finding(r["ident"], levels.get(severity, severity), f"{path}:{line}", r["desc"])
        )
    return found


def parse_zap(data):
    levels = {"0": "info", "1": "low", "2": "medium", "3": "high"}
    if not data.get("site"):
        raise ValueError("ZAP n'a analyse aucun site")
    return [
        finding(
            a["pluginid"],
            levels[str(a["riskcode"])],
            (a.get("instances") or [{}])[0].get("uri", site["@name"]),
            f"{a['alert']} ({a['count']} fois)",
        )
        for site in data["site"]
        for a in site["alerts"]
    ]


PARSERS = {
    "gitleaks": parse_gitleaks,
    "bandit": parse_bandit,
    "semgrep": parse_semgrep,
    "trivy-deps": parse_trivy,
    "trivy-image": parse_trivy,
    "hadolint": parse_hadolint,
    "checkov": parse_checkov,
    "zizmor": parse_zizmor,
    "zap": parse_zap,
}


def check_exceptions(exceptions, max_days, today):
    """Garde les exceptions valides. Une exception mal remplie est une erreur de politique."""
    active, problems = [], []
    for e in exceptions:
        missing = [
            k
            for k in ("tool", "id", "where", "reason", "owner", "created", "expires")
            if not e.get(k)
        ]
        if missing:
            problems.append(f"Exception {e.get('id', '?')} : champs manquants {', '.join(missing)}")
            continue
        created = dt.date.fromisoformat(e["created"])
        expires = dt.date.fromisoformat(e["expires"])
        if created > today or (expires - created).days > max_days:
            problems.append(f"Exception {e['id']} : duree superieure a {max_days} jours")
        elif expires < today:
            problems.append(f"Exception {e['id']} expiree le {expires}")
        else:
            active.append(e)
    return active, problems


def evaluate(reports, tools, policy, exceptions, today):
    order = policy["severity_order"]
    active, problems = check_exceptions(exceptions, policy["max_exception_days"], today)
    rows = []
    for tool in tools:
        rule = policy["tools"][tool]
        try:
            data = json.loads((reports / f"{tool}.json").read_text(encoding="utf-8"))
            found = PARSERS[tool](data)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
            detail = f"{type(exc).__name__}: {exc}"
            problems.append(f"Rapport {tool} absent ou illisible ({detail[:200]})")
            continue
        for f in found:
            if f["severity"] not in order:
                f["severity"] = "high"  # severite inconnue : on reste prudent
            excused = any(
                e["tool"] == tool and e["id"] == f["id"] and f["where"].startswith(e["where"])
                for e in active
            )
            over = order.index(f["severity"]) >= order.index(rule["block_from"])
            unfixed = rule.get("ignore_unfixed") and not f["fix"]
            f["status"] = (
                "exception"
                if excused
                else "sans correctif"
                if over and unfixed
                else "bloquant"
                if over
                else "toléré"
            )
            rows.append({"tool": tool, "category": rule["category"], **f})
    blocked = bool(problems) or any(r["status"] == "bloquant" for r in rows)
    return {"blocked": blocked, "problems": problems, "findings": rows}


def to_markdown(result, stage, tools, policy):
    order = policy["severity_order"][::-1]
    audit = policy["mode"] == "audit"
    verdict = "PASSE"
    if result["blocked"]:
        verdict = "BLOCAGE (mode audit : non appliqué)" if audit else "BLOQUÉ"
    lines = [f"## Quality gate « {stage} » : {verdict}", ""]
    lines += [f"- {p}" for p in result["problems"]] + [""]
    lines += ["| Outil | Contrôle | " + " | ".join(order) + " | Bloquants |"]
    lines += ["|---|---|" + "---:|" * (len(order) + 1)]
    for tool in tools:
        rows = [r for r in result["findings"] if r["tool"] == tool]
        counts = [str(sum(r["severity"] == s for r in rows)) for s in order]
        blocking = sum(r["status"] == "bloquant" for r in rows)
        category = policy["tools"][tool]["category"]
        lines.append(f"| {tool} | {category} | {' | '.join(counts)} | {blocking} |")
    shown = sorted(
        (r for r in result["findings"] if r["status"] != "toléré"),
        key=lambda r: (r["status"] != "bloquant", order.index(r["severity"])),
    )
    if shown:
        lines += [
            "",
            "| Statut | Sévérité | Règle | Où | Problème | Corrigé en |",
            "|---|---|---|---|---|---|",
        ]
        for r in shown[:50]:
            cells = [r["status"], r["severity"], r["id"], r["where"], r["message"], r["fix"]]
            lines.append(
                "| " + " | ".join(c.replace("|", "\\|").replace("<", "&lt;") for c in cells) + " |"
            )
        if len(shown) > 50:
            lines.append(f"\n{len(shown) - 50} autres lignes dans le rapport JSON.")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--stage", required=True)
    parser.add_argument("--reports", type=Path, required=True)
    parser.add_argument("--tools", nargs="+", required=True, choices=sorted(PARSERS))
    parser.add_argument("--policy", type=Path, default=ROOT / "policy.json")
    parser.add_argument("--exceptions", type=Path, default=ROOT / "exceptions.json")
    args = parser.parse_args(argv)
    policy = json.loads(args.policy.read_text(encoding="utf-8"))
    exceptions = json.loads(args.exceptions.read_text(encoding="utf-8"))
    result = evaluate(args.reports, args.tools, policy, exceptions, dt.date.today())
    result["stage"] = args.stage
    markdown = to_markdown(result, args.stage, args.tools, policy)
    (args.reports / f"gate-{args.stage}.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (args.reports / f"gate-{args.stage}.md").write_text(markdown, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(markdown)
    return 1 if result["blocked"] and policy["mode"] != "audit" else 0


if __name__ == "__main__":
    sys.exit(main())
