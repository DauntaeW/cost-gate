#!/usr/bin/env python3
"""Phase 6G end-to-end acceptance matrix."""
import copy, hashlib, json, os, tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from decimal import Decimal

ROOT=Path(__file__).resolve().parents[1]
import sys
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.cost_policy import PolicyError, evaluate_cost_policy
from scripts.plan_cost_reconciliation import ReconciliationError, reconcile
from scripts.policy_governance import GovernanceError, validate_transition
from scripts.pricing_integrity import IntegrityError, IntegrityViolation, validate

NOW=datetime(2026,12,26,12,0,tzinfo=timezone.utc)
def canon(x): return (json.dumps(x,sort_keys=True,indent=2,default=str)+"\n").encode()
def load(p): return json.loads((ROOT/p).read_text(encoding="utf-8-sig"))
def cp(): return load("policies/cost-policy.json")
def up(): return load("policies/estimation-uncertainty-policy.json")
def pp(): return load("policies/pricing-integrity-policy.json")
def report(total="20",usage="0"):
    base=format(Decimal(total)-Decimal(usage),"f")
    return {"report_version":"1.0.0","currency":"USD","estimator":{"name":"infracost","version":"2.23.0"},
    "summary":{"resource_count":1,"costed_resource_count":1,"total_monthly_cost_usd":total,"resource_total_monthly_cost_usd":total,"reconciled":True},
    "resources":[{"resource_id":"phase6g|aws_instance.acceptance","address":"aws_instance.acceptance","type":"aws_instance",
    "tags":{"Environment":"dev","Owner":"platform-engineering","Project":"cost-gate"},"is_supported":True,"is_free":False,"unsupported_pricing":False,
    "base_monthly_cost_usd":base,"usage_monthly_cost_usd":usage,"monthly_cost_usd":total,
    "cost_components":[{"resource_address":"aws_instance.acceptance","component_path":"aws_instance.acceptance.cost_components[0]","name":"Acceptance compute","unit":"hours","price":"1","quantity":total,"base_monthly_cost_usd":base,"usage_monthly_cost_usd":usage,"total_monthly_cost_usd":total,"usage_based":Decimal(usage)>0}]}]}
def plan():
    return {"planned_values":{"root_module":{"resources":[{"address":"aws_instance.acceptance","mode":"managed","type":"aws_instance","values":{}}],"child_modules":[]}},
    "resource_changes":[{"address":"aws_instance.acceptance","mode":"managed","change":{"actions":["no-op"]}}],
    "configuration":{"provider_config":{"aws":{"expressions":{"region":{"constant_value":"us-east-1"}}}}}}
def rec_report(supported=True,include=True):
    rs=[{"resource_id":"phase6g|aws_instance.acceptance","address":"aws_instance.acceptance","type":"aws_instance","is_supported":supported,"unsupported_pricing":not supported,"monthly_cost_usd":"20"}] if include else []
    return {"report_version":"1.0.0","currency":"USD","summary":{"reconciled":True},"resources":rs}
def metadata(region="us-east-1",generated="2026-12-26T11:30:00Z"):
    return {"metadata_version":"1.0.0","estimate_generated_at":generated,"estimator":{"name":"infracost","version":"2.23.0"},"pricing_region":region,
    "pricing_catalog":{"timestamp":None,"freshness":"unverifiable","reason":"Authoritative pricing catalog timestamp is not exposed by Infracost JSON."},
    "source":{"terraform_plan_format_version":"1.2","terraform_version":"1.15.8"}}
def validate_required_pricing_metadata(value):
    if value is None:
        raise IntegrityViolation("Required pricing metadata is absent; evaluation denied.")
    return value

def valid_scenario():
    result=evaluate_cost_policy(cp(),report(),"dev",up())
    validate(pricing_policy(),validate_required_pricing_metadata(metadata()),
             {"estimator":{"name":"infracost","version":"2.23.0"}},"dev",NOW)
    transition=governance_unchanged()
    if transition.get("status") != "PASS":
        raise RuntimeError("Unchanged approved policy did not pass governance")
    return result

def governance_unchanged():
    current=cp()
    with tempfile.TemporaryDirectory() as td:
        d=Path(td); a=d/"base.json"; b=d/"candidate.json"; m=d/"approvals.json"; t=d/"trusted.json"
        raw=canon(current); a.write_bytes(raw); b.write_bytes(raw)
        m.write_bytes(canon({"approval_manifest_version":"1.0.0","approved_transitions":[]}))
        t.write_bytes(canon({"policy_version":current["policy_version"],"policy_sha256":hashlib.sha256(raw).hexdigest()}))
        return validate_transition(a,b,m,t,now=NOW)

def governance(same=False):
    old=cp(); new=copy.deepcopy(old); new["environments"]["dev"]["monthly_budget_usd"]=90
    if not same: new["policy_version"]="1.1.0"
    with tempfile.TemporaryDirectory() as td:
        d=Path(td); a=d/"base.json"; b=d/"candidate.json"; m=d/"approvals.json"; t=d/"trusted.json"
        raw=canon(old); a.write_bytes(raw); b.write_bytes(canon(new)); m.write_bytes(canon({"approval_manifest_version":"1.0.0","approved_transitions":[]}))
        t.write_bytes(canon({"policy_version":old["policy_version"],"policy_sha256":hashlib.sha256(raw).hexdigest()}))
        return validate_transition(a,b,m,t,now=NOW)
def case(name,expected,fn):
    try:
        value=fn(); actual=value.get("status","ERROR") if isinstance(value,dict) else str(value); detail=None
    except (IntegrityViolation,GovernanceError) as e: actual,detail="DENY",str(e)
    except (PolicyError,IntegrityError,ReconciliationError,OSError,ValueError,TypeError) as e: actual,detail="ERROR",str(e)
    except Exception as e: actual,detail="ERROR",f"Unexpected {type(e).__name__}: {e}"
    return {"scenario":name,"expected":expected,"actual":actual,"result":"PASS" if actual==expected else "FAIL","detail":detail}
def main():
    c=[]
    c.append(case("valid estimate, fresh metadata, approved policy","PASS",lambda:valid_scenario()))
    c.append(case("uncertainty exceeds environment threshold","DENY",lambda:evaluate_cost_policy(cp(),report("20","6"),"dev",up())))
    c.append(case("unsupported pricing","DENY",lambda:reconcile(plan(),rec_report(False))))
    c.append(case("stale pricing metadata","DENY",lambda:validate(pp(),metadata(generated=(NOW-timedelta(hours=25)).isoformat().replace("+00:00","Z")),{"estimator":{"name":"infracost","version":"2.23.0"}},"dev",NOW)))
    c.append(case("missing required pricing metadata","DENY",lambda:validate_required_pricing_metadata(None)))
    c.append(case("incorrect pricing region","DENY",lambda:validate(pp(),metadata("us-west-2"),{"estimator":{"name":"infracost","version":"2.23.0"}},"dev",NOW)))
    c.append(case("unapproved policy modification","DENY",lambda:governance(False)))
    c.append(case("same policy version with changed content","DENY",lambda:governance(True)))
    c.append(case("fully reconciled Terraform plan","PASS",lambda:reconcile(plan(),rec_report(),{"pricing_region":"us-east-1"})))
    c.append(case("missing estimate for planned resource","DENY",lambda:reconcile(plan(),rec_report(include=False))))
    def malformed():
        r=report(); r["resources"][0]["monthly_cost_usd"]="NaN"; return evaluate_cost_policy(cp(),r,"dev",up())
    c.append(case("malformed monetary input","ERROR",malformed))
    def duplicate():
        r=report(); x=copy.deepcopy(r["resources"][0]); x["resource_id"]="different-id"; r["resources"].append(x)
        r["summary"].update(resource_count=2,costed_resource_count=2,total_monthly_cost_usd="40",resource_total_monthly_cost_usd="40")
        return evaluate_cost_policy(cp(),r,"dev",up())
    c.append(case("duplicate resource identity/address","ERROR",duplicate))
    def totals():
        r=report(); r["summary"]["total_monthly_cost_usd"]="21"; return evaluate_cost_policy(cp(),r,"dev",up())
    c.append(case("inconsistent report and resource totals","ERROR",totals))
    def deterministic():
        args=(cp(),report(),"dev",up()); out=[canon(evaluate_cost_policy(*copy.deepcopy(args))) for _ in range(5)]
        if len(set(out))!=1: raise RuntimeError("Repeated decisions are not byte-identical")
        return {"status":"PASS"}
    c.append(case("five repeated identical evaluations","PASS",deterministic))
    e={"acceptance_version":"1.0.0","status":"PASS" if all(x["result"]=="PASS" for x in c) else "FAIL","source_commit":os.environ.get("GITHUB_SHA","local"),"scenario_count":len(c),"passed":sum(x["result"]=="PASS" for x in c),"failed":sum(x["result"]=="FAIL" for x in c),"results":c}
    out=ROOT/"artifacts"/"phase-6g"/"acceptance-matrix.json"; out.parent.mkdir(parents=True,exist_ok=True); out.write_bytes(canon(e)); print(json.dumps(e,sort_keys=True))
    return 0 if e["status"]=="PASS" else 1
if __name__=="__main__": raise SystemExit(main())
