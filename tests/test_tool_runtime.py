import json
import unittest

from agent.brain import BrainError
from agent.llm import LLMResponse, OfflineMockClient
from agent.tool_runtime import AgentTool, AgentToolRuntime, ToolRegistry
from agent.engine import execute


class SequenceClient:
    def __init__(self, messages):
        self.messages = list(messages)
        self.calls = 0
        self.requests = []
    def generate(self, request):
        self.calls += 1
        self.requests.append(request)
        text = self.messages.pop(0)
        return LLMResponse(
            text=json.dumps(text), model="fixture-model", provider="fixture",
            input_tokens=10, output_tokens=20, estimated_cost_usd=0.0, is_mock=False,
        )


class ToolRuntimeAcceptanceTests(unittest.TestCase):
    def test_ab007_acceptance_handler_checks_runtime_and_test_artifacts(self):
        result = execute(
            {"id": "AB-007", "role": "developer", "kind": "agent_runtime"},
            {}, {},
        )
        self.assertTrue(result["ok"], result.get("metrics"))
        self.assertTrue(all(result["metrics"]["checks"].values()))


class ToolPermissionAcceptanceTests(unittest.TestCase):
    def test_ab013_acceptance_handler_checks_role_permissions(self):
        result = execute({"id": "AB-013", "role": "quality_controller", "kind": "tool_permissions"}, {}, {})
        self.assertTrue(result["ok"], result.get("metrics"))
        self.assertTrue(all(result["metrics"]["checks"].values()))

class ToolRegistryTests(unittest.TestCase):
    def test_unknown_tool_is_rejected(self):
        with self.assertRaisesRegex(BrainError, "Unknown tool"):
            ToolRegistry().invoke("not_registered", {}, role="market_researcher")

    def test_arguments_are_schema_checked(self):
        registry = ToolRegistry([AgentTool(
            name="lookup", description="Read one item",
            handler=lambda args: {"value": args["key"]},
            required_arguments=("key",), allowed_arguments=("key",),
            allowed_roles=("market_researcher",),
        )])
        with self.assertRaisesRegex(BrainError, "Unexpected"):
            registry.invoke("lookup", {"key": "x", "extra": True}, role="market_researcher")
        self.assertEqual(registry.invoke("lookup", {"key": "x"}, role="market_researcher"), {"value": "x"})

    def test_role_permissions_are_enforced_and_filtered(self):
        registry = ToolRegistry([AgentTool(
            name="edit", description="Propose code edits",
            handler=lambda args: {"ok": True}, allowed_arguments=(),
            allowed_roles=("developer",),
        )])
        self.assertEqual(registry.descriptions(role="market_researcher"), [])
        self.assertEqual(len(registry.descriptions(role="developer")), 1)
        with self.assertRaisesRegex(BrainError, "not allowed"):
            registry.invoke("edit", {}, role="market_researcher")
    def test_side_effect_tool_is_blocked(self):
        registry = ToolRegistry([AgentTool(
            name="publish", description="Publish externally",
            handler=lambda args: {"ok": True},
            allowed_arguments=(), requires_approval=True,
            allowed_roles=("growth_launch",),
        )])
        with self.assertRaisesRegex(BrainError, "human approval"):
            registry.invoke("publish", {}, role="growth_launch")

    def test_oversized_tool_output_is_rejected(self):
        registry = ToolRegistry([AgentTool(
            name="lookup", description="Read one item",
            handler=lambda args: {"value": "x" * 20001},
            allowed_arguments=(), allowed_roles=("market_researcher",),
        )])
        with self.assertRaisesRegex(BrainError, "20,000-character"):
            registry.invoke("lookup", {}, role="market_researcher")


class AgentToolRuntimeTests(unittest.TestCase):
    def test_offline_mode_never_runs_tools(self):
        called = []
        registry = ToolRegistry([AgentTool(
            name="lookup", description="Lookup",
            handler=lambda args: called.append(args),
            allowed_arguments=(), allowed_roles=("market_researcher",),
        )])
        result = AgentToolRuntime(OfflineMockClient(), registry).run(
            "market_researcher", "Summarise sources", {}
        )
        self.assertEqual(result["execution_mode"], "offline_mock")
        self.assertEqual(called, [])

    def test_live_client_requires_explicit_approval(self):
        client = SequenceClient([{"type": "final", "result": {}}])
        runtime = AgentToolRuntime(client, ToolRegistry(), live_approved=False)
        with self.assertRaisesRegex(BrainError, "not approved"):
            runtime.run("market_researcher", "Summarise sources", {})
        self.assertEqual(client.calls, 0)

    def test_tool_loop_executes_allowlisted_tool_then_validates_final_result(self):
        source = "https://example.test/source"
        client = SequenceClient([
            {"type": "tool_call", "tool": "read_source", "arguments": {"url": source}},
            {"type": "final", "result": {
                "status": "draft",
                "summary": "A summary based on the supplied source.",
                "artifact": {"research_summary": {"finding": "fixture"}},
                "evidence": [{"source": source}],
                "assumptions": [], "risks": [],
                "confidence": "low", "requires_human_approval": True,
            }},
        ])
        registry = ToolRegistry([AgentTool(
            name="read_source", description="Read supplied public source",
            handler=lambda args: {"url": args["url"], "content": "fixture text"},
            required_arguments=("url",), allowed_arguments=("url",),
            allowed_roles=("market_researcher",),
        )])
        result = AgentToolRuntime(client, registry, live_approved=True).run(
            "market_researcher", "Summarise supplied sources", {"url": source}
        )
        self.assertEqual(client.calls, 2)
        self.assertEqual(result["tool_steps"], 2)
        self.assertEqual(result["tool_trace"][0]["tool"], "read_source")
        self.assertEqual(result["execution_mode"], "live")
        self.assertEqual(client.requests[0].json_schema["properties"]["result"]["properties"]["artifact"]["additionalProperties"], False)

    def test_role_without_tools_gets_nonempty_final_only_schema(self):
        client = SequenceClient([{"type": "final", "result": {
            "status": "draft", "summary": "Task plan prepared.",
            "artifact": {"task_plan": {"steps": ["Review source"]}},
            "evidence": [], "assumptions": [], "risks": [],
            "confidence": "low", "requires_human_approval": True,
        }}])
        result = AgentToolRuntime(client, ToolRegistry(), live_approved=True).run(
            "project_manager", "Plan research", {}
        )
        schema = client.requests[0].json_schema
        self.assertEqual(schema["properties"]["type"]["enum"], ["final"])
        self.assertNotIn("tool", schema["properties"])
        self.assertEqual(result["artifact"]["task_plan"]["steps"], ["Review source"])

    def test_quality_controller_claim_task_gets_nested_claim_schema(self):
        client = SequenceClient([{"type": "final", "result": {
            "status": "draft", "summary": "Three claims checked.",
            "artifact": {"audit_report": {"claims": [
                {"count": 4, "supported": True},
                {"count": 2, "supported": True},
                {"count": 0, "supported": True},
            ]}},
            "evidence": [], "assumptions": [], "risks": [],
            "confidence": "high", "requires_human_approval": True,
        }}])
        result = AgentToolRuntime(client, ToolRegistry(), live_approved=True).run(
            "quality_controller",
            "Check claims and return artifact.audit_report with claims.",
            {"source_text": "Synthetic source."},
        )
        schema = client.requests[0].json_schema["properties"]["result"]
        audit_report = schema["properties"]["artifact"]["properties"]["audit_report"]
        claim_item = audit_report["properties"]["claims"]["items"]
        self.assertIn("audit_report", schema["properties"]["artifact"]["required"])
        self.assertEqual(claim_item["required"], ["count", "supported"])
        self.assertEqual(result["artifact"]["audit_report"]["claims"][2]["count"], 0)

    def test_unknown_tool_request_fails_closed(self):
        client = SequenceClient([{"type": "tool_call", "tool": "shell", "arguments": {}}])
        with self.assertRaisesRegex(BrainError, "Unknown tool"):
            AgentToolRuntime(client, ToolRegistry(), live_approved=True).run(
                "developer", "Prepare an implementation plan", {}
            )

    def test_malformed_tool_protocol_fails_closed_without_tool_call(self):
        client = SequenceClient([{"type": "tool_call", "tool": "lookup", "arguments": []}])
        called = []
        registry = ToolRegistry([AgentTool(
            name="lookup", description="Lookup",
            handler=lambda args: called.append(args), allowed_arguments=(),
            allowed_roles=("market_researcher",),
        )])
        with self.assertRaisesRegex(BrainError, "arguments must be a JSON object"):
            AgentToolRuntime(client, registry, live_approved=True).run(
                "market_researcher", "Check source", {}
            )
        self.assertEqual(called, [])

    def test_empty_draft_is_downgraded_to_needs_evidence(self):
        client = SequenceClient([{"type": "final", "result": {
            "status": "draft", "summary": "No findings.", "artifact": {},
            "evidence": [], "assumptions": [], "risks": [],
            "confidence": "low", "requires_human_approval": True,
        }}])
        result = AgentToolRuntime(client, ToolRegistry(), live_approved=True).run(
            "market_researcher", "Review supplied sources", {}
        )
        self.assertEqual(result["status"], "needs_evidence")
        self.assertIn("No role-specific artifact", result["summary"])

    def test_invalid_final_contract_fails_closed(self):
        client = SequenceClient([{"type": "final", "result": {
            "status": "draft", "summary": "Bad artifact.", "artifact": {"shell": {}},
            "evidence": [], "assumptions": [], "risks": [],
            "confidence": "low", "requires_human_approval": True,
        }}])
        with self.assertRaisesRegex(BrainError, "not allowed for role"):
            AgentToolRuntime(client, ToolRegistry(), live_approved=True).run(
                "market_researcher", "Review supplied sources", {}
            )
        self.assertEqual(client.calls, 1)

    def test_tool_loop_has_a_hard_step_limit(self):
        client = SequenceClient([
            {"type": "tool_call", "tool": "lookup", "arguments": {}},
            {"type": "tool_call", "tool": "lookup", "arguments": {}},
        ])
        registry = ToolRegistry([AgentTool(
            name="lookup", description="Fixture lookup",
            handler=lambda args: {"ok": True}, allowed_arguments=(),
            allowed_roles=("market_researcher",),
        )])
        result = AgentToolRuntime(
            client, registry, live_approved=True, max_steps=2
        ).run("market_researcher", "Check source", {})
        self.assertEqual(result["status"], "needs_evidence")
        self.assertEqual(len(result["tool_trace"]), 2)


if __name__ == "__main__":
    unittest.main()
