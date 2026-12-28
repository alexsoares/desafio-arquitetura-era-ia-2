#!/usr/bin/env python3
"""Gate de qualidade: roda a suíte e compara cada item com o mesmo item da baseline da v1.

Uso: python3 evals/gate.py
Código de saída: 0 aprovado, 1 reprovado.
"""

from __future__ import annotations

import json
import sys

import suite

BASELINE = suite.EVALS / "baselines" / "v1-baseline.json"
NEW = "NOVO"
MISSING = "AUSENTE"


def judge(item: dict, before: str) -> str | None:
    """Por que o item reprova o gate, ou None quando ele não reprova."""
    now = item["status"]
    if now == "PASS":
        return None
    if now != "FAIL":
        return "avaliador não executou"
    if item["incident"]:
        return "item de incidente falhando"
    if before == "PASS":
        return "regressão"
    if before == NEW:
        return "item novo falhando"
    return None


def compare(baseline: dict, report: dict) -> list[dict]:
    """Uma linha por item da execução, mais uma por item da baseline que sumiu da suíte."""
    before = {i["id"]: i["status"] for i in baseline["items"]}
    rows = []
    for item in report["items"]:
        state = before.get(item["id"], NEW)
        rows.append({**item, "before": state, "verdict": judge(item, state)})
    present = {i["id"] for i in report["items"]}
    for item in baseline["items"]:
        if item["id"] not in present:
            rows.append({**item, "before": item["status"], "status": MISSING, "verdict": "item removido da suíte",
                         "reasons": ["o item existe na baseline e não foi executado"]})
    return rows


def print_row(row: dict) -> None:
    label = "FAIL" if row["verdict"] else "PASS" if row["status"] == "PASS" else "AVISO"
    name = row["id"] + (f" ({row['incident']})" if row["incident"] else "")
    print(f"{label:5} {name:55} baseline: {row['before']:5} agora: {row['status']}", flush=True)
    if row["status"] != "PASS":
        print(f"      {row['verdict'] or 'já falhava na baseline'}", flush=True)
        for reason in row["reasons"]:
            print(f"      motivo: {reason}", flush=True)


def main() -> int:
    try:
        baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
        report = suite.run_suite()
        suite.write_report(report, suite.DEFAULT_REPORT)
        rows = compare(baseline, report)
    except Exception as exc:
        print(f"gate: REPROVADO (o gate não conseguiu executar: {type(exc).__name__}: {exc})")
        return 1
    for row in rows:
        print_row(row)
    print(f"\nrelatório: {suite.DEFAULT_REPORT.relative_to(suite.ROOT)} "
          f"(APP_ENV={report['app_env']}, {report['duration_s']} s)")
    failed = [r for r in rows if r["verdict"]]
    if failed or not rows:
        by_verdict: dict[str, int] = {}
        for row in failed:
            by_verdict[row["verdict"]] = by_verdict.get(row["verdict"], 0) + 1
        detail = ", ".join(f"{verdict}: {n}" for verdict, n in by_verdict.items()) or "nenhum item executado"
        print(f"gate: REPROVADO ({detail})")
        return 1
    print(f"gate: APROVADO ({len(rows)} itens)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
