from outsourcing_agency.service import IntakeError, build_service_plan

def test_payroll_plan_has_human_compliance_gate_and_no_execution():
    plan = build_service_plan({"process": "Monthly payroll review", "service": "payroll", "industry": "South African services"})
    assert plan["status"] == "advisory_plan"
    assert plan["permission_policy"]["execution_enabled"] is False
    assert any("Qualified human" in gate for gate in plan["risk_and_compliance_gates"])
    assert plan["model_routing"]["mode"].startswith("provider interfaces declared")

def test_support_plan_has_refund_gate():
    plan = build_service_plan({"process": "Handle support tickets", "service": "customer_support"})
    assert any("refunds" in gate for gate in plan["risk_and_compliance_gates"])

def test_unknown_service_fails_closed():
    try:
        build_service_plan({"process": "x", "service": "banking"})
    except IntakeError:
        return
    raise AssertionError("unsupported service must fail closed")

def test_empty_process_rejected():
    try:
        build_service_plan({"process": " "})
    except IntakeError:
        return
    raise AssertionError("empty process must be rejected")
