#!/usr/bin/env python3
"""Build auditable cost attribution summaries from normalized Cost Gate reports."""
from __future__ import annotations
import argparse, json, re, sys
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
VERSION = "1.0.0"
MONEY = re.compile(r"^(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$")
class AttributionError(Exception):
    """Raised when attribution input cannot be trusted."""
def obj(v, f):
    if not isinstance(v, dict): raise AttributionError(f"{f}: expected an object")
    return v
def string(v, f):
    if not isinstance(v, str) or not v.strip(): raise AttributionError(f"{f}: expected a non-empty string")
    return v.strip()
def amount(v, f):
    if isinstance(v, bool) or not isinstance(v, (str, int, Decimal)): raise AttributionError(f"{f}: expected a non-negative decimal")
    raw = str(v)
    if not MONEY.fullmatch(raw): raise AttributionError(f"{f}: invalid non-negative decimal {raw!r}")
    try: result = Decimal(raw)
    except InvalidOperation as exc: raise AttributionError(f"{f}: invalid decimal") from exc
    if not result.is_finite(): raise AttributionError(f"{f}: amount must be finite")
    return result
def fmt(v):
    if v == 0: return "0"
    s = format(v, "f")
    return s.rstrip("0").rstrip(".") if "." in s else s
def load(path):
    try:
        with Path(path).open(encoding="utf-8-sig") as stream: return obj(json.load(stream), str(path))
    except FileNotFoundError as exc: raise AttributionError(f"File not found: {path}") from exc
    except json.JSONDecodeError as exc: raise AttributionError(f"Invalid JSON in {path}, line {exc.lineno}, column {exc.colno}") from exc
def build_attribution(policy, report):
    config = obj(obj(policy, "policy").get("attribution"), "policy.attribution")
    required, allowed = config.get("required_tags"), config.get("environment_tag_values")
    if not isinstance(required, list) or not required or any(not isinstance(x, str) or not x.strip() for x in required): raise AttributionError("policy.attribution.required_tags must be a non-empty string array")
    if len(required) != len(set(required)): raise AttributionError("policy attribution tags must be unique")
    if not isinstance(allowed, list) or not allowed or any(not isinstance(x, str) for x in allowed): raise AttributionError("policy.attribution.environment_tag_values must be a non-empty string array")
    dimensions = ("Environment", "Owner", "Project")
    if not set(dimensions).issubset(required): raise AttributionError("Attribution policy must require Environment, Owner, and Project")
    if report.get("report_version") != "1.0.0": raise AttributionError("Unsupported normalized report version")
    if report.get("currency") != "USD": raise AttributionError("Normalized report currency must be USD")
    estimator = obj(report.get("estimator"), "report.estimator")
    string(estimator.get("name"), "report.estimator.name"); string(estimator.get("version"), "report.estimator.version")
    summary = obj(report.get("summary"), "report.summary")
    resources = report.get("resources")
    if not isinstance(resources, list): raise AttributionError("report.resources must be an array")
    if summary.get("reconciled") is not True: raise AttributionError("Normalized report is not reconciled")
    if summary.get("resource_count") != len(resources): raise AttributionError("Normalized report resource_count mismatch")
    declared = amount(summary.get("total_monthly_cost_usd"), "summary.total_monthly_cost_usd")
    groups = {d: defaultdict(lambda: {"cost": Decimal("0"), "count": 0}) for d in dimensions}
    inventory, seen, total = [], set(), Decimal("0")
    for index, raw in enumerate(resources):
        field = f"resources[{index}]"; item = obj(raw, field)
        rid = string(item.get("resource_id"), f"{field}.resource_id")
        if rid in seen: raise AttributionError(f"Duplicate resource identity: {rid}")
        seen.add(rid); address = string(item.get("address"), f"{field}.address")
        rtype = string(item.get("type"), f"{field}.type")
        cost = amount(item.get("monthly_cost_usd"), f"{address}.monthly_cost_usd")
        tags = obj(item.get("tags"), f"{address}.tags")
        if any(not isinstance(k, str) or not isinstance(v, str) for k, v in tags.items()): raise AttributionError(f"{address}.tags: keys and values must be strings")
        values = {}
        for tag in required:
            value = tags.get(tag)
            if not isinstance(value, str) or not value.strip(): raise AttributionError(f"{address}: missing required attribution tag {tag}")
            values[tag] = value.strip()
        if values["Environment"] not in allowed: raise AttributionError(f"{address}: invalid Environment tag {values['Environment']!r}")
        for dimension in dimensions:
            key = values[dimension]; groups[dimension][key]["cost"] += cost; groups[dimension][key]["count"] += 1
        total += cost
        inventory.append({"resource_id": rid, "address": address, "type": rtype, "environment": values["Environment"], "owner": values["Owner"], "project": values["Project"], "monthly_cost_usd": fmt(cost)})
    if total != declared: raise AttributionError("Attribution resource total does not reconcile with normalized report summary")
    dimensions_out = {}
    for dimension in dimensions:
        entries = [{"name": key, "monthly_cost_usd": fmt(value["cost"]), "resource_count": value["count"]} for key, value in sorted(groups[dimension].items(), key=lambda pair: pair[0].casefold())]
        if sum((Decimal(x["monthly_cost_usd"]) for x in entries), Decimal("0")) != total: raise AttributionError(f"{dimension} attribution does not reconcile")
        dimensions_out[dimension.lower()] = entries
    inventory.sort(key=lambda x: x["resource_id"])
    return {"attribution_version": VERSION, "currency": "USD", "cost_period": "monthly", "source_report_version": report["report_version"], "summary": {"resource_count": len(inventory), "total_monthly_cost_usd": fmt(total), "reconciled": True}, "dimensions": dimensions_out, "resources": inventory}
def render_markdown(document):
    lines = ["### Cost attribution", "", "**Total:** $" + f"{Decimal(document['summary']['total_monthly_cost_usd']):,.2f}/month across {document['summary']['resource_count']} resources.", ""]
    for dimension in ("environment", "owner", "project"):
        lines += [f"**By {dimension.title()}**", "", f"| {dimension.title()} | Resources | Monthly cost |", "|---|---:|---:|"]
        entries = document["dimensions"][dimension]
        for item in entries:
            label = item["name"].replace("|", "\\|").replace("\n", " ")
            lines.append(f"| {label} | {item['resource_count']} | $" + f"{Decimal(item['monthly_cost_usd']):,.2f} |")
        if not entries: lines.append("| No resources | 0 | $0.00 |")
        lines.append("")
    return "\n".join(lines)
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", required=True); parser.add_argument("--report", required=True)
    parser.add_argument("--output", default="-"); parser.add_argument("--markdown")
    args = parser.parse_args()
    try:
        result = build_attribution(load(args.policy), load(args.report))
        payload = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if args.output == "-": print(payload, end="")
        else:
            path = Path(args.output); path.parent.mkdir(parents=True, exist_ok=True); path.write_text(payload, encoding="utf-8")
        if args.markdown:
            path = Path(args.markdown); path.parent.mkdir(parents=True, exist_ok=True); path.write_text(render_markdown(result), encoding="utf-8")
        return 0
    except (AttributionError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr); return 2
if __name__ == "__main__": sys.exit(main())
