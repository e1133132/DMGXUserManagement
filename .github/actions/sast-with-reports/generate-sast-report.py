#!/usr/bin/env python3
"""Convert Semgrep JSON output into HTML/Markdown/summary reports."""

from __future__ import annotations

import html
import json
import sys
from datetime import datetime, timezone
from pathlib import Path


def load_findings(semgrep_json: Path) -> list[dict]:
    if not semgrep_json.exists():
        return []
    raw = json.loads(semgrep_json.read_text(encoding="utf-8-sig"))
    findings = []
    for result in raw.get("results", []):
        extra = result.get("extra", {})
        meta = extra.get("metadata", {})
        findings.append(
            {
                "check_id": result.get("check_id", ""),
                "path": result.get("path", ""),
                "start_line": result.get("start", {}).get("line", 0),
                "end_line": result.get("end", {}).get("line", 0),
                "severity": (extra.get("severity") or "INFO").upper(),
                "message": extra.get("message", ""),
                "cwe": ", ".join(str(x) for x in meta.get("cwe", [])[:3]) if isinstance(meta.get("cwe"), list) else str(meta.get("cwe", "")),
                "owasp": ", ".join(str(x) for x in meta.get("owasp", [])[:3]) if isinstance(meta.get("owasp"), list) else str(meta.get("owasp", "")),
            }
        )
    severity_order = {"ERROR": 0, "WARNING": 1, "INFO": 2}
    findings.sort(key=lambda f: (severity_order.get(f["severity"], 9), f["path"], f["start_line"]))
    return findings


def build_html(findings: list[dict]) -> str:
    rows = []
    for f in findings:
        css = f["severity"].lower()
        rows.append(
            f"<tr class='{css}'>"
            f"<td>{html.escape(f['severity'])}</td>"
            f"<td><code>{html.escape(f['check_id'])}</code></td>"
            f"<td>{html.escape(f['path'])}:{f['start_line']}</td>"
            f"<td>{html.escape(f['cwe'] or '-')}</td>"
            f"<td>{html.escape(f['owasp'] or '-')}</td>"
            f"<td>{html.escape(f['message'])}</td>"
            "</tr>"
        )
    body = "\n".join(rows) if rows else '<tr><td colspan="6">No SAST findings.</td></tr>'
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>SAST Report (Semgrep)</title>
  <style>
    body {{ font-family: Segoe UI, sans-serif; margin: 2rem; color: #1a1a1a; }}
    table {{ border-collapse: collapse; width: 100%; }}
    th, td {{ border: 1px solid #ddd; padding: 0.5rem 0.75rem; text-align: left; vertical-align: top; }}
    th {{ background: #f5f5f5; }}
    tr.error td:first-child {{ color: #b00020; font-weight: 600; }}
    tr.warning td:first-child {{ color: #a15c00; font-weight: 600; }}
    code {{ font-size: 0.9em; }}
  </style>
</head>
<body>
  <h1>SAST Report (Semgrep)</h1>
  <p>Generated at {generated}</p>
  <p>Total findings: {len(findings)}</p>
  <table>
    <thead>
      <tr>
        <th>Severity</th>
        <th>Rule</th>
        <th>Location</th>
        <th>CWE</th>
        <th>OWASP</th>
        <th>Message</th>
      </tr>
    </thead>
    <tbody>
      {body}
    </tbody>
  </table>
</body>
</html>
"""


def build_annotations(findings: list[dict]) -> str:
    lines = []
    for f in findings[:100]:
        level = "error" if f["severity"] == "ERROR" else "warning"
        path = f["path"].replace("\\", "/")
        message = f["message"].replace("\n", " ").replace("%", "%25").replace("\r", "")
        lines.append(
            f"::{level} file={path},line={f['start_line']}::[SAST] {f['check_id']}: {message}"
        )
    return "\n".join(lines) + ("\n" if lines else "")


def build_summary(findings: list[dict], exit_code: int) -> str:
    errors = sum(1 for f in findings if f["severity"] == "ERROR")
    warnings = sum(1 for f in findings if f["severity"] == "WARNING")
    infos = sum(1 for f in findings if f["severity"] == "INFO")
    status = "passed" if exit_code == 0 else "failed"
    lines = [
        f"## SAST Results ({status})",
        "",
        f"- Exit code: `{exit_code}`",
        f"- Findings: `{len(findings)}` (error={errors}, warning={warnings}, info={infos})",
        "",
    ]
    if findings:
        lines += [
            "| Severity | Rule | Location | Message |",
            "| --- | --- | --- | --- |",
        ]
        for f in findings[:40]:
            lines.append(
                f"| {f['severity']} | `{f['check_id']}` | `{f['path']}:{f['start_line']}` | {f['message']} |"
            )
        if len(findings) > 40:
            lines.append(f"\n_...and {len(findings) - 40} more. See HTML artifact._")
    else:
        lines.append("No SAST findings reported.")
    return "\n".join(lines)


def main() -> int:
    if len(sys.argv) < 4:
        print("Usage: generate-sast-report.py <report-dir> <semgrep-json> <exit-code>")
        return 2

    report_dir = Path(sys.argv[1])
    semgrep_json = Path(sys.argv[2])
    exit_code = int(sys.argv[3])
    report_dir.mkdir(parents=True, exist_ok=True)

    findings = load_findings(semgrep_json)
    summary = {
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "tool": "semgrep",
        "exitCode": exit_code,
        "findingCount": len(findings),
        "passed": exit_code == 0,
        "findings": findings,
    }

    (report_dir / "sast-report.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (report_dir / "sast-report.html").write_text(build_html(findings), encoding="utf-8")
    (report_dir / "sast-summary.md").write_text(build_summary(findings, exit_code), encoding="utf-8")
    (report_dir / "sast-annotations.txt").write_text(build_annotations(findings), encoding="utf-8")

    # Fallback SARIF if Semgrep did not emit one
    sarif_path = report_dir / "sast-report.sarif"
    if not sarif_path.exists():
        sarif_path.write_text(json.dumps(build_sarif(findings), indent=2), encoding="utf-8")
    return 0


def build_sarif(findings: list[dict]) -> dict:
    results = []
    rules = {}
    for f in findings:
        rule_id = f["check_id"] or "semgrep.unknown"
        rules[rule_id] = {
            "id": rule_id,
            "shortDescription": {"text": rule_id},
            "fullDescription": {"text": f["message"][:256] or rule_id},
            "defaultConfiguration": {
                "level": "error" if f["severity"] == "ERROR" else "warning"
            },
        }
        results.append(
            {
                "ruleId": rule_id,
                "level": "error" if f["severity"] == "ERROR" else "warning",
                "message": {"text": f["message"] or rule_id},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": f["path"].replace("\\", "/")},
                            "region": {"startLine": max(1, int(f["start_line"] or 1))},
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
                        "name": "semgrep",
                        "informationUri": "https://semgrep.dev",
                        "rules": list(rules.values()),
                    }
                },
                "results": results,
            }
        ],
    }


if __name__ == "__main__":
    raise SystemExit(main())
