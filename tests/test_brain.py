import json
import unittest
from pathlib import Path
from dataclasses import dataclass

from agent.brain import (
    AgentBrain, BrainError, ROLE_REGISTRY, _quality_controller_claim_schema,
    _validate_json_schema, build_offline_brain,
)
from agent.llm import LLMResponse


class FakeClient:
    def __init__(self, text, *, is_mock=False):
        self.text = text
        self.is_mock = is_mock
        self.requests = []

    def generate(self, request):
        self.requests.append(request)
        return LLMResponse(
            text=self.text, model="fake-model", provider="test",
            input_tokens=10, output_tokens=20, estimated_cost_usd=0.001,
            is_mock=self.is_mock,
        )


class AgentBrainTests(unittest.TestCase):
    def test_registry_covers_studio_specialists(self):
        expected = {
            "project_manager", "market_researcher", "business_analyst",
            "product_strategist", "product_designer", "developer",
            "quality_controller", "growth_launch", "analytics",
        }
        self.assertTrue(expected.issubset(ROLE_REGISTRY))

    def test_default_brain_is_offline_and_never_calls_paid_provider(self):
        brain = build_offline_brain()
        result = brain.dispatch("market_researcher", "Review supplied evidence", {"items": []})
        self.assertEqual(brain.mode, "offline")
        self.assertEqual(result["execution_mode"], "offline_mock")
        self.assertEqual(result["confidence"], "none")
        self.assertTrue(result["requires_human_approval"])

    def test_unknown_role_is_rejected(self):
        with self.assertRaisesRegex(BrainError, "Unknown"):
            build_offline_brain().dispatch("ceo", "Review", {})

    def test_external_side_effect_task_is_rejected(self):
        with self.assertRaisesRegex(BrainError, "external side effect"):
            build_offline_brain().dispatch("growth_launch", "Publish listing", {})

    def test_live_structured_response_is_validated(self):
        payload = {
            "status": "needs_evidence", "summary": "Need independent reviews.",
            "artifact": {"comparison": {}}, "evidence": [], "assumptions": ["No sales data"],
            "risks": ["Low confidence"], "confidence": "low",
            "requires_human_approval": True,
        }
        client = FakeClient(json.dumps(payload))
        brain = AgentBrain(client, live_approved=True)
        result = brain.dispatch("business_analyst", "Compare supplied alternatives", {"alternatives": []})
        self.assertEqual(result["execution_mode"], "live")
        self.assertEqual(result["model"], "fake-model")
        self.assertTrue(client.requests)

    def test_claim_audit_task_sends_json_schema_and_validates_nested_claims(self):
        payload = {
            "status": "draft", "summary": "Three claims checked against the supplied text.",
            "artifact": {"audit_report": {"claims": [
                {"count": 4, "supported": True},
                {"count": 2, "supported": True},
                {"count": 0, "supported": True},
            ]}},
            "evidence": [], "assumptions": [], "risks": [],
            "confidence": "high", "requires_human_approval": True,
        }
        client = FakeClient(json.dumps(payload))
        result = AgentBrain(client, live_approved=True).dispatch(
            "quality_controller",
            "Review three claims and return artifact.audit_report with an array of claims.",
            {"source_text": "Synthetic source."},
        )
        request = client.requests[0]
        self.assertEqual(request.json_schema, _quality_controller_claim_schema())
        self.assertEqual(len(result["artifact"]["audit_report"]["claims"]), 3)

    def test_claim_audit_schema_is_scoped_to_quality_controller(self):
        payload = {
            "status": "draft", "summary": "Fixture result.",
            "artifact": {"comparison": {}}, "evidence": [], "assumptions": [],
            "risks": [], "confidence": "low", "requires_human_approval": True,
        }
        client = FakeClient(json.dumps(payload))
        AgentBrain(client, live_approved=True).dispatch(
            "business_analyst", "Review an audit_report claims request.", {}
        )
        self.assertIsNone(client.requests[0].json_schema)

        qc_client = FakeClient(json.dumps({
            **payload, "artifact": {"test_results": {"passed": True}},
        }))
        AgentBrain(qc_client, live_approved=True).dispatch(
            "quality_controller", "Review the supplied test results.", {}
        )
        self.assertIsNone(qc_client.requests[0].json_schema)

    def test_both_archived_quality_controller_answers_fail_claim_schema_offline(self):
        root = Path(__file__).resolve().parents[1]
        saved_responses = (
            root / "docs/agent_trials/qc_save_menu_recheck/raw_model_response.txt",
            root / "docs/agent_trials/qc_save_menu_recheck/retry_02/raw_model_response.txt",
        )
        schema = _quality_controller_claim_schema()
        for response_path in saved_responses:
            with self.subTest(response=response_path.name, run=response_path.parent.name):
                payload = json.loads(response_path.read_text(encoding="utf-8"))
                with self.assertRaisesRegex(BrainError, "JSON Schema validation failed"):
                    _validate_json_schema(payload, schema)

    def test_live_client_is_not_called_without_explicit_approval(self):
        client = FakeClient("{}")
        brain = AgentBrain(client, live_approved=False)
        with self.assertRaisesRegex(BrainError, "not approved"):
            brain.dispatch("market_researcher", "Summarise supplied sources", {})
        self.assertEqual(client.requests, [])

    def test_hallucinated_evidence_url_is_rejected(self):
        payload = {
            "status": "draft", "summary": "Found a source.",
            "artifact": {"research_summary": {}}, "evidence": [{"source": "https://invented.example/source"}],
            "assumptions": [], "risks": [], "confidence": "low",
            "requires_human_approval": True,
        }
        brain = AgentBrain(FakeClient(json.dumps(payload)), live_approved=True)
        with self.assertRaisesRegex(BrainError, "not supplied"):
            brain.dispatch("market_researcher", "Summarise supplied sources", {
                "sources": [{"url": "https://real.example/source"}]
            })

    def test_supplied_evidence_url_is_accepted(self):
        source = "https://real.example/source"
        payload = {
            "status": "draft", "summary": "Summary grounded in supplied source.",
            "artifact": {"research_summary": {}}, "evidence": [{"source": source}],
            "assumptions": [], "risks": [], "confidence": "medium",
            "requires_human_approval": True,
        }
        brain = AgentBrain(FakeClient(json.dumps(payload)), live_approved=True)
        result = brain.dispatch("market_researcher", "Summarise supplied sources", {
            "sources": [{"url": source}]
        })
        self.assertEqual(result["evidence"][0]["source"], source)

    def test_malformed_live_output_fails_closed(self):
        brain = AgentBrain(FakeClient("not json"), live_approved=True)
        with self.assertRaisesRegex(BrainError, "valid JSON"):
            brain.dispatch("market_researcher", "Summarise supplied sources", {})

    def test_missing_contract_fields_fail_closed(self):
        brain = AgentBrain(FakeClient(json.dumps({"status": "draft"})), live_approved=True)
        with self.assertRaisesRegex(BrainError, "missing required"):
            brain.dispatch("market_researcher", "Summarise supplied sources", {})


if __name__ == "__main__":
    unittest.main()
