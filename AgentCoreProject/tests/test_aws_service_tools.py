import importlib.util
import os
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import boto3


ROOT = Path(__file__).resolve().parents[1]
HANDLER_PATH = ROOT / "lambda_functions" / "wastenot" / "handler.py"
KNOWLEDGE_BASE_TEXT = """
| Food type | Room temperature | Refrigerated | Notes |
| Cooked rice and grain dishes | 4 hours | 1 day | |
| Cooked meat and poultry | 2 hours | 1 day | |
| Dairy-based dishes and desserts | 2 hours | 1 day | |
## Impact formulas
- Cost avoided: 3.0 currency units per meal
- CO2 avoided: 2.5 kg CO2 equivalent per rescued meal
- Water avoided: 1000 liters per meal
"""


def load_handler():
    os.environ["AWS_REGION"] = "us-west-2"
    dynamodb = MagicMock()
    clients = {}
    parameter_names = []

    def client_factory(service_name, **kwargs):
        if service_name == "ssm":
            client = MagicMock()

            def get_parameter(Name, **options):
                parameter_names.append(Name)
                return {
                    "Parameter": {
                        "Value": (
                            "unit-test-secret"
                            if Name.endswith("token-secret")
                            else Name.rsplit("/", 1)[-1]
                        )
                    }
                }
            client.get_parameter.side_effect = get_parameter
        else:
            client = MagicMock()
        clients[service_name] = client
        return client

    with patch.object(boto3, "client", side_effect=client_factory), patch.object(
        boto3, "resource", return_value=dynamodb
    ):
        spec = importlib.util.spec_from_file_location("wastenot_lambda_handler", HANDLER_PATH)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    module._test_clients = clients
    module._test_dynamodb = dynamodb
    module._test_ssm_parameter_names = parameter_names
    return module


class AwsServiceToolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tools = load_handler()

    def setUp(self):
        for client in self.tools._test_clients.values():
            client.reset_mock()
        self.tools._test_dynamodb.reset_mock()
        self.tools._test_dynamodb.Table.side_effect = None
        self.tools._test_dynamodb.Table.return_value = MagicMock()
        self.tools.bedrock_agent.retrieve.return_value = {
            "retrievalResults": [{"content": {"text": KNOWLEDGE_BASE_TEXT}}]
        }

    def test_holding_time_uses_retrieved_rules(self):
        self.assertEqual(
            self.tools._holding_time_minutes("chicken biryani", "room_temp"),
            (120, "meat and poultry"),
        )
        self.assertEqual(
            self.tools._holding_time_minutes("chicken biryani", "refrigerated"),
            (1440, "meat and poultry"),
        )

    def test_missing_knowledge_base_rule_fails_closed(self):
        self.tools.bedrock_agent.retrieve.return_value = {"retrievalResults": []}
        with self.assertRaisesRegex(RuntimeError, "No Knowledge Base guidance"):
            self.tools._holding_time_minutes("chicken biryani", "room_temp")

    def test_urgency_requests_clarification_for_unsupported_storage(self):
        result = self.tools.score_urgency(
            "lentil soup",
            25,
            storage_condition="hot/ambient",
        )

        self.assertEqual(result["status"], "needs_clarification")
        self.assertIn("room_temp or refrigerated", result["error"])
        self.tools.bedrock_agent.retrieve.assert_not_called()

    def test_urgency_scores_explicit_refrigerated_storage(self):
        result = self.tools.score_urgency(
            "chicken biryani",
            30,
            storage_condition="refrigerated",
        )

        self.assertEqual(result["urgency_level"], "LOW")
        self.assertEqual(result["safe_window_mins"], 1440)
        self.assertEqual(result["remaining_mins"], 1410)

    def test_token_secret_is_loaded_only_when_needed(self):
        tools = load_handler()
        token_secret_parameter = "/app/workshop/wastenot/token-secret"

        self.assertIsNone(tools._TOKEN_SECRET)
        self.assertNotIn(token_secret_parameter, tools._test_ssm_parameter_names)
        self.assertEqual(tools._token_secret(), b"unit-test-secret")
        self.assertIn(token_secret_parameter, tools._test_ssm_parameter_names)

    def test_signed_check_token_is_verifiable_without_process_state(self):
        payload = {
            "tray_id": "tray-1",
            "recipient_id": "recipient-1",
            "expires_at": int(time.time()) + 600,
        }
        token = self.tools._encode_token_payload(payload)
        self.assertEqual(self.tools._decode_check_token(token), payload)
        self.assertIsNone(self.tools._decode_check_token(token + "tampered"))

    def test_find_matches_uses_location_routes_and_dynamodb(self):
        recipients = self.tools._test_dynamodb.Table.return_value
        recipients.scan.return_value = {
            "Items": [{
                "recipient_id": "recipient-1",
                "name": "Recipient",
                "need": "10",
                "dietary_needs": "halal",
                "latitude": "24.7",
                "longitude": "46.6",
            }]
        }
        self.tools.geo.geocode.return_value = {
            "ResultItems": [{"Position": [46.5, 24.6]}]
        }
        self.tools.routes.calculate_routes.return_value = {
            "Routes": [{"Summary": {"Distance": 2500, "Duration": 900}}]
        }

        result = self.tools.find_matches(
            "chicken", 10, "pickup address", 5, "halal"
        )

        self.assertEqual(result["candidates"][0]["distance_km"], 2.5)
        self.assertEqual(result["candidates"][0]["travel_time_mins"], 15)
        self.tools.routes.calculate_routes.assert_called_once()

    def test_optimize_route_excludes_recipient_with_unknown_allergen_profile(self):
        recipients = self.tools._test_dynamodb.Table.return_value
        candidate = {
            "recipient_id": "recipient-1",
            "name": "Recipient",
            "need": 10,
            "dietary_needs": "halal",
            "distance_km": 1,
            "travel_time_mins": 5,
        }

        for profile in (None, []):
            with self.subTest(profile=profile):
                recipient = {
                    "recipient_id": "recipient-1",
                    "name": "Recipient",
                    "need": "10",
                    "dietary_needs": "halal",
                }
                if profile is not None:
                    recipient["allergen_restrictions"] = profile
                recipients.scan.return_value = {"Items": [recipient]}

                with patch.object(
                    self.tools, "find_matches", return_value={"candidates": [candidate]}
                ), patch.object(self.tools, "check_constraints") as check_constraints:
                    result = self.tools.optimize_route(
                        "chicken biryani",
                        10,
                        "24.7, 46.6",
                        dietary_info="halal",
                        allergens=["peanuts"],
                        cooked_mins_ago=30,
                        storage_condition="room_temp",
                    )

                self.assertEqual(result["placements"], [])
                self.assertEqual(result["unplaced"], 10)
                self.assertIn(
                    "compatibility is unknown",
                    result["allergen_conflicts"][0]["reason"],
                )
                check_constraints.assert_not_called()

    def test_optimize_route_accepts_explicit_no_allergen_restrictions(self):
        recipients = self.tools._test_dynamodb.Table.return_value
        recipients.scan.return_value = {
            "Items": [{
                "recipient_id": "recipient-1",
                "name": "Recipient",
                "need": "10",
                "dietary_needs": "halal",
                "allergen_restrictions": "none",
            }]
        }
        candidate = {
            "recipient_id": "recipient-1",
            "name": "Recipient",
            "need": 10,
            "dietary_needs": "halal",
            "distance_km": 1,
            "travel_time_mins": 5,
        }
        with patch.object(
            self.tools, "find_matches", return_value={"candidates": [candidate]}
        ), patch.object(
            self.tools,
            "check_constraints",
            return_value={
                "valid_matches": [{
                    "tray_id": "T-recipient-1",
                    "recipient_id": "recipient-1",
                    "check_token": "signed-token",
                }]
            },
        ) as check_constraints:
            result = self.tools.optimize_route(
                "chicken biryani",
                10,
                "24.7, 46.6",
                dietary_info="halal",
                allergens=["peanuts"],
                cooked_mins_ago=30,
                storage_condition="room_temp",
            )

        self.assertEqual(result["total_placed"], 10)
        self.assertEqual(result["placements"][0]["check_token"], "signed-token")
        check_constraints.assert_called_once()

    def test_optimize_route_matches_tree_nut_restriction_to_cashews(self):
        recipients = self.tools._test_dynamodb.Table.return_value
        recipients.scan.return_value = {
            "Items": [{
                "recipient_id": "recipient-1",
                "name": "Recipient",
                "need": "10",
                "dietary_needs": "halal",
                "allergen_restrictions": "tree nuts",
            }]
        }
        candidate = {
            "recipient_id": "recipient-1",
            "name": "Recipient",
            "need": 10,
            "dietary_needs": "halal",
            "distance_km": 1,
            "travel_time_mins": 5,
        }

        with patch.object(
            self.tools, "find_matches", return_value={"candidates": [candidate]}
        ), patch.object(self.tools, "check_constraints") as check_constraints:
            result = self.tools.optimize_route(
                "chicken biryani",
                10,
                "24.7, 46.6",
                dietary_info="halal",
                allergens=["cashews"],
                cooked_mins_ago=30,
                storage_condition="room_temp",
            )

        self.assertEqual(result["placements"], [])
        self.assertEqual(result["unplaced"], 10)
        self.assertIn("restriction against 'cashews'", result["allergen_conflicts"][0]["reason"])
        check_constraints.assert_not_called()

    def test_notifications_are_published_to_sns(self):
        recipients = self.tools._test_dynamodb.Table.return_value
        recipients.scan.return_value = {
            "Items": [{"recipient_id": "recipient-1", "name": "Recipient"}]
        }
        self.tools.sns.publish.return_value = {"MessageId": "sns-message-1"}

        result = self.tools.send_notification(
            "recipient-1",
            [{"food_type": "stew", "portions": 4, "allergens": ["sesame"]}],
            12,
        )

        self.assertEqual(result["notification_id"], "sns-message-1")
        self.tools.sns.publish.assert_called_once()
        self.assertEqual(
            self.tools.sns.publish.call_args.kwargs["TopicArn"],
            "alerts-topic-arn",
        )

    def test_delivery_confirmation_is_persisted_once(self):
        donor_table = self.tools._test_dynamodb.Table.return_value
        donor_table.get_item.return_value = {"Item": {"donor_id": "donor-1"}}
        driver_table = MagicMock()
        driver_table.get_item.return_value = {
            "Item": {
                "driver_id": "driver-1",
                "available": "false",
                "active_dispatch_id": "dispatch-1",
                "remaining_stops": 2,
            }
        }
        driver_table.update_item.return_value = {}
        self.tools._test_dynamodb.Table.side_effect = lambda name: (
            donor_table if name == self.tools.DONORS else driver_table
        )

        result = self.tools.confirm_delivery(
            "delivery-1", "recipient-1", 3, "donor-1", "driver-1", "dispatch-1"
        )

        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(result["driver_status"], "assigned")
        donor_table.update_item.assert_called_once()
        self.assertIn(
            "delivery_ids = list_append",
            donor_table.update_item.call_args.kwargs["UpdateExpression"],
        )
        driver_table.update_item.assert_called_once()

    def test_duplicate_delivery_confirmation_does_not_increment_again(self):
        donor_table = self.tools._test_dynamodb.Table.return_value
        donor_table.get_item.return_value = {
            "Item": {
                "donor_id": "donor-1",
                "deliveries": [{"delivery_id": "delivery-1"}],
            }
        }
        driver_table = MagicMock()
        driver_table.get_item.return_value = {
            "Item": {
                "driver_id": "driver-1",
                "available": "false",
                "active_dispatch_id": "dispatch-1",
                "remaining_stops": 2,
            }
        }
        self.tools._test_dynamodb.Table.side_effect = lambda name: (
            donor_table if name == self.tools.DONORS else driver_table
        )

        result = self.tools.confirm_delivery(
            "delivery-1", "recipient-1", 3, "donor-1", "driver-1", "dispatch-1"
        )

        self.assertEqual(result["status"], "already_confirmed")
        donor_table.update_item.assert_not_called()
        driver_table.update_item.assert_called_once()

    def test_impact_uses_persisted_deliveries_and_knowledge_base_formulas(self):
        donor_table = self.tools._test_dynamodb.Table.return_value
        donor_table.get_item.return_value = {
            "Item": {
                "donor_id": "donor-1",
                "deliveries": [{"quantity": 4, "confirmed_at": "2026-12-01T10:00:00+00:00"}],
            }
        }

        result = self.tools.get_impact("donor-1", "2026-12")

        self.assertEqual(result["meals_rescued"], 4)
        self.assertEqual(result["cost_avoided"], 12)
        self.assertEqual(result["co2_avoided_kg"], 10)
        self.assertEqual(result["water_avoided_l"], 4000)

    def test_dispatch_uses_live_route_and_reserves_driver(self):
        recipients = MagicMock()
        recipients.scan.return_value = {
            "Items": [{
                "recipient_id": "recipient-1",
                "latitude": "24.7",
                "longitude": "46.6",
            }]
        }
        drivers = MagicMock()
        drivers.scan.return_value = {
            "Items": [{"driver_id": "driver-1", "available": "true"}]
        }
        self.tools._test_dynamodb.Table.side_effect = lambda name: (
            recipients if name == self.tools.RECIPIENTS else drivers
        )
        self.tools.geo.geocode.return_value = {
            "ResultItems": [{"Position": [46.5, 24.6]}]
        }
        self.tools.routes.calculate_routes.return_value = {
            "Routes": [{"Summary": {"Distance": 3000, "Duration": 600}}]
        }
        token = self.tools._encode_token_payload({
            "tray_id": "tray-1",
            "recipient_id": "recipient-1",
            "safe_until": time.time() + 1800,
            "expires_at": int(time.time()) + 600,
        })

        result = self.tools.dispatch_driver(
            "pickup address",
            [{
                "recipient_id": "recipient-1",
                "tray_ids": ["tray-1"],
                "check_tokens": [token],
            }],
        )

        self.assertEqual(result["status"], "assigned")
        self.assertTrue(result["driver_id"])
        self.assertTrue(result["dispatch_id"])
        self.assertEqual(result["route"][0]["eta_mins"], 10)
        self.assertTrue(result["route"][0]["delivery_id"])
        drivers.update_item.assert_called_once()
        self.assertEqual(
            drivers.update_item.call_args.kwargs["ExpressionAttributeValues"][":remaining_stops"],
            1,
        )

    def test_final_stop_releases_driver_after_confirmation(self):
        donor_table = self.tools._test_dynamodb.Table.return_value
        donor_table.get_item.return_value = {"Item": {"donor_id": "donor-1"}}
        driver_table = MagicMock()
        driver_table.get_item.return_value = {
            "Item": {
                "driver_id": "driver-1",
                "available": "false",
                "active_dispatch_id": "dispatch-1",
                "remaining_stops": 1,
            }
        }
        self.tools._test_dynamodb.Table.side_effect = lambda name: (
            donor_table if name == self.tools.DONORS else driver_table
        )

        result = self.tools.confirm_delivery(
            "delivery-1", "recipient-1", 3, "donor-1", "driver-1", "dispatch-1"
        )

        self.assertEqual(result["driver_status"], "available")
        self.assertIn(
            "REMOVE active_dispatch_id, remaining_stops",
            driver_table.update_item.call_args.kwargs["UpdateExpression"],
        )


if __name__ == "__main__":
    unittest.main()
