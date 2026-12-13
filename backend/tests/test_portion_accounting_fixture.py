import asyncio
import json
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("AWS_REGION", "us-west-2")

from fastapi import HTTPException

from backend import server


class PortionAccountingFixtureTests(unittest.TestCase):
    def setUp(self):
        server.STATE_STORE.clear()
        server.RUNTIME_SESSION.clear()
        server.CONVERSATION_HISTORY.clear()

    def test_fixture_reconciles_50_portions_without_claiming_delivery(self):
        result = asyncio.run(
            server.reset_demo(server.ResetRequest(scenario="portion-accounting"))
        )
        state = server.load_state(result["session_id"])
        accounting = state["portion_accounting"]

        self.assertTrue(result["simulation_only"])
        self.assertEqual(
            result["portion_accounting"]["unaccounted_portions"], 0
        )
        self.assertEqual(accounting["available_portions"], 50)
        self.assertEqual(
            sum(item["portions"] for item in accounting["allocations"]), 40
        )
        self.assertEqual(accounting["unplaced_portions"], 10)
        self.assertEqual(accounting["delivered_portions"], 0)
        self.assertEqual(accounting["unaccounted_portions"], 0)
        self.assertEqual(state["impact"]["meals_rescued"], 0)

    def test_fixture_session_cannot_invoke_live_agent(self):
        result = asyncio.run(
            server.reset_demo(server.ResetRequest(scenario="portion-accounting"))
        )
        request = server.ChatRequest(
            prompt="Dispatch the food",
            session_id=result["session_id"],
        )

        with patch.object(server, "invoke_agent") as invoke_agent:
            with self.assertRaises(HTTPException) as error:
                asyncio.run(server.chat(request))

        self.assertEqual(error.exception.status_code, 409)
        invoke_agent.assert_not_called()

    def test_empty_session_remains_live_agent_mode(self):
        result = asyncio.run(server.reset_demo(server.ResetRequest(scenario="empty")))

        self.assertFalse(result["simulation_only"])
        self.assertNotIn("portion_accounting", server.load_state(result["session_id"]))

    def test_arabic_ui_preference_is_passed_to_agent(self):
        request = server.ChatRequest(
            prompt="Find recipients",
            session_id="arabic-language-test",
            language="ar",
        )
        agent_result = {"response": "تم", "tool_calls": [], "duration_ms": 1}

        with patch.object(server, "invoke_agent", return_value=agent_result) as invoke_agent:
            asyncio.run(server.chat(request))

        prompt = invoke_agent.call_args.args[0]
        self.assertIn("Reply to the user in Arabic", prompt)
        self.assertIn("Find recipients", prompt)

    def test_live_route_accounting_stays_open_until_confirmations(self):
        session_id = "live-accounting-test"
        server.save_state(session_id, server._fresh_state(session_id))
        route_call = {
            "tool": "optimize_route",
            "tool_use_id": "route-call-1",
            "input_raw": json.dumps({
                "food_type": "rice",
                "total_portions": 50,
            }),
            "result_raw": json.dumps({
                "total_placed": 40,
                "unplaced": 10,
                "placements": [
                    {"recipient_id": "REC-01", "name": "Shelter", "portions": 25},
                    {"recipient_id": "REC-02", "name": "Home", "portions": 15},
                ],
                "refused_ngos": [],
            }),
        }

        server._update_state_from_tool_calls(session_id, [route_call])
        accounting = server.load_state(session_id)["portion_accounting"]
        self.assertEqual(accounting["available_portions"], 50)
        self.assertEqual(accounting["planned_portions"], 40)
        self.assertEqual(accounting["pending_confirmation_portions"], 40)
        self.assertEqual(accounting["unplaced_portions"], 10)
        self.assertEqual(accounting["unaccounted_portions"], 0)
        self.assertFalse(accounting["closeout_complete"])

        delivery_calls = [
            {
                "tool": "confirm_delivery",
                "result_raw": json.dumps({
                    "delivered": True,
                    "status": "confirmed",
                    "delivery_id": "delivery-1",
                    "recipient_id": "REC-01",
                    "quantity": 25,
                }),
            },
            {
                "tool": "confirm_delivery",
                "result_raw": json.dumps({
                    "delivered": True,
                    "status": "confirmed",
                    "delivery_id": "delivery-2",
                    "recipient_id": "REC-02",
                    "quantity": 15,
                }),
            },
        ]
        server._update_state_from_tool_calls(session_id, delivery_calls)
        accounting = server.load_state(session_id)["portion_accounting"]
        self.assertEqual(accounting["delivered_portions"], 40)
        self.assertEqual(accounting["pending_confirmation_portions"], 0)
        self.assertEqual(accounting["unplaced_portions"], 10)
        self.assertTrue(accounting["closeout_complete"])
        self.assertEqual(accounting["status"], "closed")

    def test_live_route_accounting_separates_safety_refusals(self):
        session_id = "refusal-accounting-test"
        server.save_state(session_id, server._fresh_state(session_id))

        server._update_state_from_tool_calls(session_id, [{
            "tool": "optimize_route",
            "tool_use_id": "route-call-refused",
            "input_raw": json.dumps({
                "food_type": "cream dessert",
                "total_portions": 12,
            }),
            "result_raw": json.dumps({
                "total_placed": 0,
                "unplaced": 12,
                "placements": [],
                "refused_ngos": [{
                    "recipient_id": "REC-01",
                    "name": "Shelter",
                    "portions": 12,
                    "reason": "Expired",
                }],
            }),
        }])

        accounting = server.load_state(session_id)["portion_accounting"]
        self.assertEqual(accounting["safety_refused_portions"], 12)
        self.assertEqual(accounting["unplaced_portions"], 0)
        self.assertEqual(accounting["unaccounted_portions"], 0)
        self.assertTrue(accounting["closeout_complete"])

    def test_live_route_with_unknown_refusal_quantity_requires_review(self):
        session_id = "unknown-refusal-accounting-test"
        server.save_state(session_id, server._fresh_state(session_id))

        server._update_state_from_tool_calls(session_id, [{
            "tool": "optimize_route",
            "tool_use_id": "route-call-unknown-refusal",
            "input_raw": json.dumps({"food_type": "soup", "total_portions": 12}),
            "result_raw": json.dumps({
                "total_placed": 0,
                "unplaced": 12,
                "placements": [],
                "refused_ngos": [{"recipient_id": "REC-01", "reason": "Expired"}],
            }),
        }])

        accounting = server.load_state(session_id)["portion_accounting"]
        self.assertEqual(accounting["status"], "needs_review")
        self.assertFalse(accounting["closeout_complete"])
        self.assertEqual(accounting["unplaced_portions"], 12)


if __name__ == "__main__":
    unittest.main()
