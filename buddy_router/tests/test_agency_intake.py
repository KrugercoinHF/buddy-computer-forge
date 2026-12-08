import unittest

from buddy_router.agency_intake import (
    INTAKE_INDEX,
    check_agent_permission,
    create_intake,
    get_catalog,
)


class AgencyIntakeTests(unittest.TestCase):
    def sample(self, **overrides):
        data = {
            "company": "Example South African employer",
            "country": "South Africa",
            "service": "payroll",
            "process": "Collect monthly inputs, reconcile totals and prepare reports.",
            "outcome": "Reduce manual hand-offs and improve exception visibility.",
            "team_size": "51-200",
            "systems": "Example payroll system and accounting ledger",
            "data_classification": "confidential",
        }
        data.update(overrides)
        return data

    def test_catalog_has_multiple_service_lines(self):
        catalog = get_catalog()
        self.assertGreaterEqual(len(catalog["services"]), 8)
        self.assertIn("payroll", {service["id"] for service in catalog["services"]})

    def test_payroll_intake_returns_human_gates_and_no_live_ml_claim(self):
        result = create_intake(self.sample())
        self.assertEqual(result["service"], "payroll")
        self.assertEqual(result["risk_level"], "R2")
        self.assertTrue(any("qualified payroll" in gate.lower() for gate in result["human_gates"]))
        self.assertFalse(result["model_plan"]["provider_calls_enabled"])
        self.assertFalse(result["model_plan"]["training_enabled"])
        self.assertEqual(result["model_plan"]["active_engine_kind"], "deterministic_rules")
        self.assertTrue(all(item["status"] == "proposed_not_connected" for item in result["model_plan"]["candidate_ml_capabilities"]))
        self.assertFalse(result["safety"]["employee_or_salary_data_requested"])
        self.assertFalse(result["safety"]["financial_transactions_enabled"])

    def test_intake_rejects_unknown_fields_that_could_include_contact_or_secret_data(self):
        payload = self.sample()
        payload["email"] = "someone@example.com"
        with self.assertRaisesRegex(ValueError, "Do not submit contact details"):
            create_intake(payload)

    def test_intake_rejects_raw_employee_records_field(self):
        payload = self.sample()
        payload["employee_records"] = [{"name": "Example"}]
        with self.assertRaisesRegex(ValueError, "Do not submit contact details"):
            create_intake(payload)

    def test_confidential_data_adds_data_protection_gate(self):
        result = create_intake(self.sample(data_classification="restricted"))
        self.assertTrue(any("data-protection" in gate.lower() for gate in result["human_gates"]))

    def test_invalid_service_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "catalogue"):
            create_intake(self.sample(service="magic"))

    def test_index_retains_minimal_metadata_not_process_text(self):
        result = create_intake(self.sample(process="UNIQUE-PRIVATE-PROCESS-TEXT"))
        items = INTAKE_INDEX.list()
        stored = next(item for item in items if item["intake_id"] == result["intake_id"])
        self.assertNotIn("process", stored)
        self.assertNotIn("UNIQUE-PRIVATE-PROCESS-TEXT", repr(stored))
        self.assertNotIn("company", stored)

    def test_analyst_can_only_perform_registered_advisory_action(self):
        allowed = check_agent_permission({
            "agent_role": "analyst",
            "action": "read_anonymised_sample",
            "resource_scope": "demo:read-only-sample",
        })
        self.assertEqual(allowed["policy"], "allow_advisory")
        self.assertTrue(allowed["allowed"])
        self.assertFalse(allowed["execution_enabled"])

    def test_role_scope_violation_is_denied(self):
        result = check_agent_permission({
            "agent_role": "analyst",
            "action": "send_external_message",
            "resource_scope": "crm:demo",
        })
        self.assertEqual(result["policy"], "approval_required")
        self.assertFalse(result["allowed"])
        self.assertFalse(result["execution_enabled"])

    def test_payroll_submission_is_blocked(self):
        result = check_agent_permission({
            "agent_role": "service_specialist",
            "action": "submit_payroll",
            "resource_scope": "payroll:demo-company",
        })
        self.assertEqual(result["policy"], "blocked")
        self.assertFalse(result["allowed"])
        self.assertFalse(result["execution_enabled"])

    def test_payment_is_blocked_for_every_agent(self):
        result = check_agent_permission({
            "agent_role": "operations_agent",
            "action": "make_payment",
            "resource_scope": "finance:demo",
        })
        self.assertEqual(result["policy"], "blocked")
        self.assertFalse(result["execution_enabled"])

    def test_unknown_roles_and_actions_fail_closed(self):
        unknown_role = check_agent_permission({
            "agent_role": "super-agent",
            "action": "recommend_plan",
            "resource_scope": "demo",
        })
        unknown_action = check_agent_permission({
            "agent_role": "analyst",
            "action": "unknown_action",
            "resource_scope": "demo",
        })
        self.assertEqual(unknown_role["policy"], "deny")
        self.assertEqual(unknown_action["policy"], "deny")

    def test_permission_requires_a_resource_scope(self):
        result = check_agent_permission({
            "agent_role": "analyst",
            "action": "summarise",
            "resource_scope": "",
        })
        self.assertEqual(result["policy"], "deny")
        self.assertFalse(result["execution_enabled"])


if __name__ == "__main__":
    unittest.main()
