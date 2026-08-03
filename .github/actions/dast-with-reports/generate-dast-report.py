#!/usr/bin/env python3
"""Normalize ZAP reports into a consistent HTML/JSON/Markdown summary."""

from __future__ import annotations

import html
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET


def load_from_json(path: Path) -> list[dict]:
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    findings: list[dict] = []

    # ZAP JSON traditional format
    sites = raw.get("site", [])
    if isinstance(sites, dict):
        sites = [sites]
    for site in sites:
        alerts = site.get("alerts", [])
        for alert in alerts:
            findings.append(
                {
                    "name": alert.get("name") or alert.get("alert", "Unknown"),
                    "risk": (alert.get("riskdesc") or alert.get("risk", "Informational")).split(" ")[0],
                    "confidence": alert.get("confidence", ""),
                    "url": (alert.get("instances") or [{}])[0].get("uri", site.get("@name", "")),
                    "description": (alert.get("desc") or alert.get("description") or "")[:500],
                    "solution": (alert.get("solution") or "")[:300],
                    "cweid": str(alert.get("cweid", "")),
                    "pluginid": str(alert.get("pluginid", "")),
                }
            )

    # ZAP AF / report JSON alternate shape
    if not findings and "alerts" in raw:
        for alert in raw.get("alerts", []):
            findings.append(
                {
                    "name": alert.get("name", "Unknown"),
                    "risk": str(alert.get("risk", "Informational")),
                    "confidence": str(alert.get("confidence", "")),
                    "url": alert.get("url", ""),
                    "description": (alert.get("description") or "")[:500],
                    "solution": (alert.get("solution") or "")[:300],
                    "cweid": str(alert.get("cweid", "")),
                    "pluginid": str(alert.get("pluginId", alert.get("pluginid", ""))),
                }
            )
    return findings


def load_from_xml(path: Path) -> list[dict]:
    if not path.exists():
        return []
    root = ET.parse(path).getroot()
    findings = []
    for alert in root.findall(".//alertitem"):
        findings.append(
            {
                "name": (alert.findtext("alert") or alert.findtext("name") or "Unknown"),
                "risk": (alert.findtext("riskdesc") or alert.findtext("riskcode") or "Informational").split(" ")[0],
                "confidence": alert.findtext("confidence") or "",
                "url": (alert.findtext("uri") or ""),
                "description": (alert.findtext("desc") or "")[:500],
                "solution": (alert.findtext("solution") or "")[:300],
                "cweid": alert.findtext("cweid") or "",
                "pluginid": alert.findtext("pluginid") or "",
            }
        )
    return findings


def build_html(findings: list[dict], target: str) -> str:
    rows = []
    for f in findings:
        risk = f["risk"]
        rows.append(
            "<tr>"
            f"<td>{html.escape(risk)}</td>"
            f"<td>{html.escape(f['name'])}</td>"
            f"<td>{html.escape(f['url'] or '-')}</td>"
            f"<td>{html.escape(f['cweid'] or '-')}</td>"
            f"<td>{html.escape(f['description'] or '-')}</td>"
            f"<td>{html.escape(f['solution'] or '-')}</td>"
            "</tr>"
        )
    body = "\n".join(rows) if rows else '<tr><td colspan="6">No DAST alerts.</td></tr>'
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>DAST Report (OWASP ZAP)</title>
  <style>
    body {{ font-family: Segoe UI, sans-serif; margin: 2rem; color: #1a1a1a; }}
    table {{ border-collapse: collapse; width: 100%; }}
    th, td {{ border: 1px solid #ddd; padding: 0.5rem 0.75rem; text-align: left; vertical-align: top; }}
    th {{ background: #f5f5f5; }}
  </style>
</head>
<body>
  <h1>DAST Report (OWASP ZAP)</h1>
  <p>Target: <code>{html.escape(target)}</code></p>
  <p>Generated at {generated}</p>
  <p>Total alerts: {len(findings)}</p>
  <table>
    <thead>
      <tr>
        <th>Risk</th>
        <th>Alert</th>
        <th>URL</th>
        <th>CWE</th>
        <th>Description</th>
        <th>Solution</th>
      </tr>
    </thead>
    <tbody>
      {body}
    </tbody>
  </table>
</body>
</html>
"""


def risk_to_level(risk: str) -> str:
    value = (risk or "").lower()
    if value in {"high", "3", "critical"}:
        return "error"
    if value in {"medium", "2", "low", "1", "warning"}:
        return "warning"
    return "note"


def build_annotations(findings: list[dict]) -> str:
    lines = []
    for f in findings[:100]:
        level = "error" if risk_to_level(f["risk"]) == "error" else "warning"
        message = (f["description"] or f["name"]).replace("\n", " ").replace("%", "%25")
        lines.append(f"::{level} title=[DAST] {f['name']}::{message}")
    return "\n".join(lines) + ("\n" if lines else "")


def build_sarif(findings: list[dict], target: str) -> dict:
    results = []
    rules = {}
    for f in findings:
        rule_id = f"zap/{f.get('pluginid') or f['name']}".replace(" ", "-")
        level = risk_to_level(f["risk"])
        rules[rule_id] = {
            "id": rule_id,
            "shortDescription": {"text": f["name"]},
            "fullDescription": {"text": (f["description"] or f["name"])[:512]},
            "help": {"text": f.get("solution") or ""},
            "defaultConfiguration": {"level": level if level != "note" else "warning"},
            "properties": {"cwe": f.get("cweid") or ""},
        }
        results.append(
            {
                "ruleId": rule_id,
                "level": level if level != "note" else "warning",
                "message": {
                    "text": f"{f['name']} @ {f.get('url') or target}: {(f.get('description') or '')[:300]}"
                },
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {
                                "uri": "src/UserManagement.Api/Program.cs"
                            },
                            "region": {"startLine": 1},
                        }
                    }
                ],
            }
        )
    return {
        "version": "2.1.0",
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "OWASP ZAP Baseline",
                        "informationUri": "https://www.zaproxy.org/",
                        "rules": list(rules.values()),
                    }
                },
                "results": results,
                "properties": {"target": target},
            }
        ],
    }


def build_summary(findings: list[dict], target: str, exit_code: int) -> str:
    status = "passed" if exit_code in (0, 2) else "failed"
    # ZAP baseline: 0=ok, 1=fail, 2=warnings
    lines = [
        f"## DAST Results ({status})",
        "",
        f"- Target: `{target}`",
        f"- ZAP exit code: `{exit_code}`",
        f"- Alerts: `{len(findings)}`",
        "",
    ]
    if findings:
        lines += [
            "| Risk | Alert | URL | CWE |",
            "| --- | --- | --- | --- |",
        ]
        for f in findings[:40]:
            lines.append(
                f"| {f['risk']} | {f['name']} | `{f['url']}` | {f['cweid'] or '-'} |"
            )
        if len(findings) > 40:
            lines.append(f"\n_...and {len(findings) - 40} more. See HTML artifact._")
    else:
        lines.append("No DAST alerts reported.")
    return "\n".join(lines)


def main() -> int:
    if len(sys.argv) < 5:
        print("Usage: generate-dast-report.py <report-dir> <target> <exit-code> <json-or-xml>")
        return 2

    report_dir = Path(sys.argv[1])
    target = sys.argv[2]
    exit_code = int(sys.argv[3])
    source = Path(sys.argv[4])
    report_dir.mkdir(parents=True, exist_ok=True)

    findings = load_from_json(source) if source.suffix.lower() == ".json" else load_from_xml(source)
    summary = {
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "tool": "owasp-zap-baseline",
        "target": target,
        "exitCode": exit_code,
        "alertCount": len(findings),
        "passed": exit_code in (0, 2),
        "alerts": findings,
    }

    (report_dir / "dast-report.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (report_dir / "dast-report.html").write_text(build_html(findings, target), encoding="utf-8")
    (report_dir / "dast-summary.md").write_text(build_summary(findings, target, exit_code), encoding="utf-8")
    (report_dir / "dast-annotations.txt").write_text(build_annotations(findings), encoding="utf-8")
    (report_dir / "dast-report.sarif").write_text(
        json.dumps(build_sarif(findings, target), indent=2), encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
