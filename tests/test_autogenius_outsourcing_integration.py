import json

from outsourcing_agency.orchestrator import orchestrate_intake


def test_autogenius_orchestrates_intake_and_assigns_specialists():
    plan = orchestrate_intake({
        "process": "Review monthly payroll inputs",
        "service": "payroll",
        "industry": "South African services",
    })
    assert plan["coordinator"] == "AutoGenius"
    assert plan["status"] == "workflow_planned"
    assert plan["routing"]["primary_department"]
    assert {item["role"] for item in plan["routing"]["specialist_assignments"]} == {
        "HR operations", "Finance", "Compliance reviewer"
    }
    assert plan["model_routing"]["recommended_profiles"] == ["local", "openai"]
    assert plan["model_routing"]["provider_calls_enabled"] is False
    assert plan["permission_policy"]["execution_enabled"] is False
    assert all(not item["execution_enabled"] for item in plan["routing"]["specialist_assignments"])


def test_intake_persists_workflow_metadata_without_client_process_text(monkeypatch):
    from outsourcing_agency import api

    writes = []
    monkeypatch.setattr(api, "execute", lambda sql, params=(): writes.append((sql, tuple(params))) or 1)
    request = api.IntakeRequest(
        process="Confidential payroll details must not be persisted",
        service="payroll",
        industry="South African services",
    )
    result = api.create_intake_plan(request)

    assert result["workflow_tracking"]["state"] == "planned"
    assert result["workflow_tracking"]["workflow_id"]
    assert len(writes) == 2
    stored_payload = json.loads(writes[0][1][2])
    assert stored_payload["coordinator"] == "AutoGenius"
    assert "Confidential payroll details" not in json.dumps(stored_payload)
    assert writes[1][1][1] == "AGENCY_WORKFLOW_PLANNED"


def test_workflow_result_is_owner_recorded_and_audited(monkeypatch):
    from outsourcing_agency import api

    writes = []
    monkeypatch.setattr(
        api,
        "fetch_one",
        lambda sql, params=(): {"id": params[0], "status": "planned"},
    )
    monkeypatch.setattr(api, "execute", lambda sql, params=(): writes.append((sql, tuple(params))) or 1)
    result = api.record_workflow_result(
        "workflow-123",
        api.WorkflowResultRequest(state="completed", summary="Owner verified the deliverable."),
    )
    assert result["result"]["recorded_by"] == "authenticated_owner"
    assert result["execution_enabled"] is False
    assert len(writes) == 2
    assert writes[0][1][0] == "completed"
    assert writes[1][1][1] == "AGENCY_WORKFLOW_RESULT_RECORDED"
