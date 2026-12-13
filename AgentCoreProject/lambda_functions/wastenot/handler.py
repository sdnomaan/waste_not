import base64
import datetime
import hashlib
import hmac
import json
import os
import re
import secrets
import time
import uuid
import boto3

REGION = os.environ.get("AWS_REGION") or boto3.session.Session().region_name
if not REGION:
    raise RuntimeError("AWS region is not configured")

ddb = boto3.resource("dynamodb", region_name=REGION)
ssm = boto3.client("ssm", region_name=REGION)
geo = boto3.client("geo-places", region_name=REGION)
routes = boto3.client("geo-routes", region_name=REGION)
sns = boto3.client("sns", region_name=REGION)
bedrock_agent = boto3.client("bedrock-agent-runtime", region_name=REGION)


def _p(name, with_decryption=False):
    return ssm.get_parameter(Name=name, WithDecryption=with_decryption)["Parameter"]["Value"]


DONORS = _p("/app/workshop/wastenot/donors-table")
RECIPIENTS = _p("/app/workshop/wastenot/recipients-table")
DRIVERS = _p("/app/workshop/wastenot/drivers-table")
ALERTS = _p("/app/workshop/wastenot/alerts-topic-arn")
KB_ID = _p("/app/workshop/wastenot/knowledge-base-id")
_TOKEN_SECRET = None


def _token_secret():
    global _TOKEN_SECRET
    if _TOKEN_SECRET is None:
        secret = _p("/app/workshop/wastenot/token-secret", with_decryption=True)
        if not secret:
            raise RuntimeError("The token-signing secret in Parameter Store is empty")
        _TOKEN_SECRET = secret.encode("utf-8")
    return _TOKEN_SECRET


def _scan_all(table, **kwargs):
    items = []
    response = table.scan(**kwargs)
    items.extend(response.get("Items", []))
    while response.get("LastEvaluatedKey"):
        response = table.scan(
            ExclusiveStartKey=response["LastEvaluatedKey"], **kwargs
        )
        items.extend(response.get("Items", []))
    return items


def _retrieve_kb(query):
    response = bedrock_agent.retrieve(
        knowledgeBaseId=KB_ID,
        retrievalQuery={"text": query},
    )
    texts = [
        item.get("content", {}).get("text", "")
        for item in response.get("retrievalResults", [])
    ]
    texts = [text for text in texts if text]
    if not texts:
        raise RuntimeError(f"No Knowledge Base guidance was found for: {query}")
    return "\n".join(texts)


def _food_category(food_type, dietary_info=""):
    value = f"{food_type} {dietary_info}".lower()
    categories = (
        ("seafood", ("seafood", "fish", "shellfish", "shrimp", "prawn")),
        ("meat and poultry", ("meat", "chicken", "poultry", "beef", "lamb", "pork")),
        ("dairy", ("dairy", "cream", "milk", "cheese", "yogurt", "dessert")),
        ("rice and grain", ("rice", "grain", "biryani", "pasta", "noodle")),
        ("vegetarian", ("vegetarian", "vegan", "vegetable", "lentil", "bean")),
        ("bread and baked goods", ("bread", "baked", "pastry", "cake")),
        ("fresh produce", ("produce", "fruit", "vegetable")),
    )
    for category, terms in categories:
        if any(term in value for term in terms):
            return category
    return ""


def _normalize_storage_condition(storage_condition):
    if not isinstance(storage_condition, str):
        return None
    normalized = storage_condition.strip().lower()
    if normalized in ("room_temp", "refrigerated"):
        return normalized
    if normalized in ("room temperature", "room-temperature"):
        return "room_temp"
    return None


def _storage_condition_error():
    return {
        "status": "needs_clarification",
        "error": (
            "Confirm storage as room_temp or refrigerated. The current safety "
            "guidance does not score hot-held, insulated, or ambiguous hot/ambient storage."
        ),
    }


ALLERGEN_RESTRICTION_ALIASES = {
    "peanut": (
        "peanut", "peanuts", "groundnut", "groundnuts", "nut", "nuts",
        "tree nut", "tree nuts",
    ),
    "peanuts": (
        "peanut", "peanuts", "groundnut", "groundnuts", "nut", "nuts",
        "tree nut", "tree nuts",
    ),
    "cashew": ("cashew", "cashews", "nut", "nuts", "tree nut", "tree nuts"),
    "cashews": ("cashew", "cashews", "nut", "nuts", "tree nut", "tree nuts"),
    "almond": ("almond", "almonds", "nut", "nuts", "tree nut", "tree nuts"),
    "almonds": ("almond", "almonds", "nut", "nuts", "tree nut", "tree nuts"),
    "pistachio": (
        "pistachio", "pistachios", "nut", "nuts", "tree nut", "tree nuts"
    ),
    "pistachios": (
        "pistachio", "pistachios", "nut", "nuts", "tree nut", "tree nuts"
    ),
    "walnut": ("walnut", "walnuts", "nut", "nuts", "tree nut", "tree nuts"),
    "walnuts": ("walnut", "walnuts", "nut", "nuts", "tree nut", "tree nuts"),
    "dairy": ("dairy", "milk", "cheese", "cream", "butter", "lactose"),
    "milk": ("dairy", "milk", "cheese", "cream", "butter", "lactose"),
    "sesame": ("sesame",),
    "gluten": ("gluten", "wheat"),
}


def _holding_time_minutes(food_type, storage_condition, dietary_info=""):
    storage_condition = _normalize_storage_condition(storage_condition)
    if storage_condition is None:
        raise ValueError("storage_condition must be 'room_temp' or 'refrigerated'")

    category = _food_category(food_type, dietary_info)
    if not category:
        raise ValueError(f"Could not identify a Knowledge Base food category for {food_type!r}")

    text = _retrieve_kb(
        f"Safe holding time for {food_type} ({category}) under "
        f"{storage_condition.replace('_', ' ')} storage"
    )
    for line in text.splitlines():
        cells = [cell.strip().lower() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 3 or category not in cells[0]:
            continue
        holding_time = cells[1] if storage_condition == "room_temp" else cells[2]
        match = re.search(
            r"(\d+(?:\.\d+)?)\s*(minutes?|mins?|hours?|hrs?|days?)",
            holding_time,
        )
        if not match:
            break
        amount = float(match.group(1))
        unit = match.group(2)
        multiplier = 1 if unit.startswith(("minute", "min")) else (
            60 if unit.startswith(("hour", "hr")) else 1440
        )
        return int(amount * multiplier), category
    raise RuntimeError(
        f"The Knowledge Base did not provide a parseable {storage_condition} holding time "
        f"for category {category!r}"
    )


def _encode_token_payload(payload):
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    encoded = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    signature = hmac.new(_token_secret(), raw, hashlib.sha256).digest()
    signed = base64.urlsafe_b64encode(signature).decode("ascii").rstrip("=")
    return f"{encoded}.{signed}"


def _decode_check_token(token):
    try:
        encoded, signed = token.split(".", 1)
        raw = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
        signature = base64.urlsafe_b64decode(signed + "=" * (-len(signed) % 4))
        expected = hmac.new(_token_secret(), raw, hashlib.sha256).digest()
        if not hmac.compare_digest(signature, expected):
            return None
        payload = json.loads(raw)
        if time.time() > payload["expires_at"]:
            return None
        return payload
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None


def _position(location):
    text = str(location).strip()
    lat_match = re.search(r"lat(?:itude)?\s*[=:]\s*(-?\d+(?:\.\d+)?)", text, re.I)
    lng_match = re.search(r"(?:lng|lon|longitude)\s*[=:]\s*(-?\d+(?:\.\d+)?)", text, re.I)
    if lat_match and lng_match:
        return [float(lng_match.group(1)), float(lat_match.group(1))]
    coordinate_match = re.fullmatch(
        r"\s*(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)\s*", text
    )
    if coordinate_match:
        return [float(coordinate_match.group(2)), float(coordinate_match.group(1))]

    results = geo.geocode(QueryText=text, MaxResults=1).get("ResultItems", [])
    if not results:
        raise ValueError(f"Amazon Location Service could not resolve {text!r}")
    return results[0]["Position"]


def _route_metrics(origin, destination):
    response = routes.calculate_routes(
        Origin=origin,
        Destination=destination,
        TravelMode="Car",
        DepartNow=True,
        OptimizeRoutingFor="FastestRoute",
        LegAdditionalFeatures=["Summary"],
    )
    route = (response.get("Routes") or [None])[0]
    if not route:
        raise RuntimeError("Amazon Location Service returned no route")
    summary = route.get("Summary", {})
    return {
        "distance_km": float(summary["Distance"]) / 1000,
        "duration_mins": float(summary["Duration"]) / 60,
    }


def _kb_impact_factors():
    text = _retrieve_kb("Impact formulas: cost avoided and CO2 avoided per meal rescued")
    cost = re.search(r"(\d+(?:\.\d+)?)\s*currency units per meal", text, re.I)
    co2 = re.search(r"(\d+(?:\.\d+)?)\s*kg\s*CO2(?: equivalent)? per rescued meal", text, re.I)
    water = re.search(r"(\d+(?:\.\d+)?)\s*liters per meal", text, re.I)
    if not cost or not co2:
        raise RuntimeError("The Knowledge Base did not provide parseable cost and CO2 formulas")
    return {
        "cost_per_meal": float(cost.group(1)),
        "co2_kg_per_meal": float(co2.group(1)),
        "water_l_per_meal": float(water.group(1)) if water else None,
    }
def score_urgency(food_type, cooked_mins_ago, storage_condition=None):
    """Score food urgency using KB holding times.

    Args:
        food_type: Type of food (e.g. "chicken biryani", "rice", "dairy dessert")
        cooked_mins_ago: Minutes since the food was cooked
        storage_condition: Explicitly confirmed "room_temp" or "refrigerated"

    Returns:
        {urgency_level, food_category, safe_window_mins, elapsed_mins, remaining_mins,
         recommended_dispatch_by, storage_condition, reasoning, kb_source}
    """
    storage_condition = _normalize_storage_condition(storage_condition)
    if storage_condition is None:
        return _storage_condition_error()

    safe_mins, category = _holding_time_minutes(food_type, storage_condition)
    elapsed = int(cooked_mins_ago)
    remaining = safe_mins - elapsed

    if remaining <= 0:
        urgency = "EXPIRED"
        reasoning = (
            f"{food_type.title()} has exceeded its {safe_mins}-minute safe holding time "
            f"({elapsed} min elapsed, {safe_mins} min limit). Do not distribute."
        )
    elif remaining <= 30:
        urgency = "CRITICAL"
        reasoning = f"Only {remaining} minutes of safe window left. Dispatch immediately — no delays."
    elif remaining <= 60:
        urgency = "HIGH"
        reasoning = f"{remaining} minutes remaining. Prioritise this batch — dispatch within 30 minutes."
    elif remaining <= 120:
        urgency = "MEDIUM"
        reasoning = f"{remaining} minutes remaining. Normal priority, dispatch within the hour."
    else:
        urgency = "LOW"
        reasoning = f"{remaining} minutes remaining. Comfortable window, standard dispatch."

    dispatch_by = (
        datetime.datetime.utcnow() + datetime.timedelta(minutes=max(0, remaining - 15))
    ).strftime("%H:%M UTC")

    return {
        "urgency_level": urgency,
        "food_category": category,
        "safe_window_mins": safe_mins,
        "elapsed_mins": elapsed,
        "remaining_mins": max(0, remaining),
        "recommended_dispatch_by": dispatch_by,
        "storage_condition": storage_condition,
        "reasoning": reasoning,
        "kb_source": "live"
    }
def handler(event, context):
    # The Gateway passes "<target>___<tool>" in the client context; strip the target prefix.
    raw = context.client_context.custom["bedrockAgentCoreToolName"]
    tool = raw.split("___")[-1] if "___" in raw else raw.split("__")[-1]
    return TOOLS[tool](**event)


def register_surplus(donor_id, food_type, quantity, expiry_time, dietary_info):
    if int(quantity) <= 0:
        raise ValueError("quantity must be greater than zero")
    donor_table = ddb.Table(DONORS)
    if not donor_table.get_item(Key={"donor_id": donor_id}).get("Item"):
        return {"status": "rejected", "error": f"Unknown donor: {donor_id}"}

    listing = {
        "listing_id": f"L-{uuid.uuid4().hex}",
        "food_type": food_type,
        "quantity": int(quantity),
        "expiry_time": expiry_time,
        "dietary_info": dietary_info,
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    donor_table.update_item(
        Key={"donor_id": donor_id},
        UpdateExpression=(
            "SET surplus_listings = list_append("
            "if_not_exists(surplus_listings, :empty), :listing)"
        ),
        ConditionExpression="attribute_exists(donor_id)",
        ExpressionAttributeValues={":empty": [], ":listing": [listing]},
    )
    return {"listing_id": listing["listing_id"], "status": "listed", **listing}


def find_matches(food_type, quantity, location, radius_km, dietary_info=""):
    origin = _position(location)
    rows = _scan_all(ddb.Table(RECIPIENTS))
    wanted = str(dietary_info).strip().lower()
    out = []
    for r in rows:
        needs = str(r.get("dietary_needs", "")).lower()
        if needs and needs not in ("none", "any") and needs not in wanted:
            continue
        destination = [float(r["longitude"]), float(r["latitude"])]
        metrics = _route_metrics(origin, destination)
        if metrics["distance_km"] > float(radius_km):
            continue
        out.append({
            "recipient_id": r["recipient_id"],
            "name": r.get("name"),
            "need": r.get("need"),
            "dietary_needs": r.get("dietary_needs"),
            "preferred_language": r.get("preferred_language"),
            "distance_km": round(metrics["distance_km"], 2),
            "travel_time_mins": max(1, round(metrics["duration_mins"])),
        })
    out.sort(key=lambda x: (x["travel_time_mins"], -int(x.get("need") or 0)))
    return {"food_type": food_type, "quantity": quantity, "candidates": out[:3]}


def dispatch_driver(pickup, drops):
    """Reserve a driver and return a Location Service route after validating tokens."""
    if not drops:
        return {"error": "At least one delivery stop is required", "status": "rejected"}

    for stop in drops:
        tokens = stop.get("check_tokens", [])
        tray_ids = stop.get("tray_ids", [])
        recipient_id = stop.get("recipient_id")
        if not tray_ids or len(tokens) != len(tray_ids):
            return {"error": "Missing check tokens for some trays", "status": "rejected"}

        stop["_token_data"] = []
        for idx, token in enumerate(tokens):
            tray_id = tray_ids[idx]
            token_data = _decode_check_token(token)
            if not token_data:
                return {"error": f"Invalid or expired check token: {token}", "status": "rejected"}
            if token_data["tray_id"] != tray_id:
                return {"error": f"Token mismatch: token for {token_data['tray_id']}, used for {tray_id}", "status": "rejected"}
            if token_data["recipient_id"] != recipient_id:
                return {"error": f"Token mismatch: token for {token_data['recipient_id']}, used for {recipient_id}", "status": "rejected"}
            stop["_token_data"].append(token_data)

    recipients = {
        row["recipient_id"]: row for row in _scan_all(ddb.Table(RECIPIENTS))
    }
    if any(stop["recipient_id"] not in recipients for stop in drops):
        return {"error": "A delivery stop references an unknown recipient", "status": "rejected"}

    for stop in drops:
        for token_data in stop["_token_data"]:
            safe_until = token_data["safe_until"]
            if not safe_until:
                return {"error": "Safety token has no food-safety deadline", "status": "rejected"}

    stops = sorted(
        drops,
        key=lambda stop: min(item["safe_until"] for item in stop["_token_data"]),
    )
    origin = _position(pickup)
    route = []
    elapsed_seconds = 0
    previous_position = origin
    for idx, stop in enumerate(stops):
        recipient = recipients[stop["recipient_id"]]
        destination = [float(recipient["longitude"]), float(recipient["latitude"])]
        metrics = _route_metrics(previous_position, destination)
        duration_seconds = metrics["duration_mins"] * 60
        elapsed_seconds += duration_seconds
        if any(time.time() + elapsed_seconds > item["safe_until"] for item in stop["_token_data"]):
            return {
                "error": f"Route ETA exceeds the validated safe window for {stop['recipient_id']}",
                "status": "rejected",
            }
        route.append({
            "stop": idx + 1,
            "recipient_id": stop["recipient_id"],
            "delivery_id": f"del_{uuid.uuid4().hex}",
            "tray_ids": stop.get("tray_ids", []),
            "items": f"{len(stop.get('tray_ids', []))} trays",
            "eta_mins": max(1, round(elapsed_seconds / 60)),
            "distance_km": round(metrics["distance_km"], 2),
            "status": "pending",
        })
        previous_position = destination

    driver_table = ddb.Table(DRIVERS)
    dispatch_id = f"dispatch_{uuid.uuid4().hex}"
    available_drivers = [
        row for row in _scan_all(driver_table)
        if (
            str(row.get("available", "")).lower() == "true"
            and not row.get("active_dispatch_id")
        )
    ]
    assigned_driver = None
    for driver in available_drivers:
        available_value = driver["available"]
        unavailable_value = False if isinstance(available_value, bool) else "false"
        try:
            driver_table.update_item(
                Key={"driver_id": driver["driver_id"]},
                UpdateExpression=(
                    "SET available = :unavailable, active_dispatch_id = :dispatch_id, "
                    "remaining_stops = :remaining_stops REMOVE completed_delivery_ids"
                ),
                ConditionExpression=(
                    "available = :available AND attribute_not_exists(active_dispatch_id)"
                ),
                ExpressionAttributeValues={
                    ":available": available_value,
                    ":unavailable": unavailable_value,
                    ":dispatch_id": dispatch_id,
                    ":remaining_stops": len(route),
                },
            )
            assigned_driver = driver["driver_id"]
            break
        except Exception as error:
            if getattr(error, "response", {}).get("Error", {}).get("Code") != "ConditionalCheckFailedException":
                raise

    if not assigned_driver:
        return {"error": "No drivers available", "status": "no_driver"}
    return {
        "driver_id": assigned_driver,
        "dispatch_id": dispatch_id,
        "pickup": pickup,
        "route": route,
        "total_stops": len(route),
        "status": "assigned"
    }


def _finish_driver_stop(driver_id, dispatch_id, delivery_id):
    driver_table = ddb.Table(DRIVERS)
    for _ in range(3):
        driver = driver_table.get_item(Key={"driver_id": driver_id}).get("Item")
        if not driver:
            return {"status": "driver_not_found"}

        completed_ids = driver.get("completed_delivery_ids", [])
        if (
            driver.get("last_dispatch_id") == dispatch_id
            and delivery_id in completed_ids
        ):
            return {"status": "already_processed"}

        if driver.get("active_dispatch_id") != dispatch_id:
            return {"status": "dispatch_mismatch"}

        if delivery_id in completed_ids:
            if int(driver.get("remaining_stops", 0)) == 0:
                available_value = driver.get("available", "false")
                available_value = (
                    True if isinstance(available_value, bool) else "true"
                )
                driver_table.update_item(
                    Key={"driver_id": driver_id},
                    UpdateExpression=(
                        "SET available = :available, last_dispatch_id = :dispatch_id "
                        "REMOVE active_dispatch_id, remaining_stops"
                    ),
                    ConditionExpression="active_dispatch_id = :dispatch_id",
                    ExpressionAttributeValues={
                        ":available": available_value,
                        ":dispatch_id": dispatch_id,
                    },
                )
                return {"status": "available"}
            return {"status": "already_processed"}

        remaining = int(driver.get("remaining_stops", 0))
        if remaining <= 0:
            return {"status": "invalid_dispatch_state"}

        available_value = driver.get("available", "false")
        available_value = True if isinstance(available_value, bool) else "true"
        if remaining == 1:
            update_expression = (
                "SET completed_delivery_ids = list_append("
                "if_not_exists(completed_delivery_ids, :empty), :delivery_id), "
                "available = :available, last_dispatch_id = :dispatch_id "
                "REMOVE active_dispatch_id, remaining_stops"
            )
            values = {
                ":empty": [],
                ":delivery_id": [delivery_id],
                ":available": available_value,
                ":dispatch_id": dispatch_id,
                ":remaining": remaining,
            }
        else:
            update_expression = (
                "SET completed_delivery_ids = list_append("
                "if_not_exists(completed_delivery_ids, :empty), :delivery_id), "
                "remaining_stops = :next_remaining"
            )
            values = {
                ":empty": [],
                ":delivery_id": [delivery_id],
                ":next_remaining": remaining - 1,
                ":dispatch_id": dispatch_id,
                ":remaining": remaining,
            }
        try:
            driver_table.update_item(
                Key={"driver_id": driver_id},
                UpdateExpression=update_expression,
                ConditionExpression=(
                    "active_dispatch_id = :dispatch_id AND remaining_stops = :remaining "
                    "AND (attribute_not_exists(completed_delivery_ids) OR "
                    "NOT contains(completed_delivery_ids, :completed_id))"
                ),
                ExpressionAttributeValues={
                    **values,
                    ":completed_id": delivery_id,
                },
            )
            return {"status": "available" if remaining == 1 else "assigned"}
        except Exception as error:
            if getattr(error, "response", {}).get("Error", {}).get("Code") != "ConditionalCheckFailedException":
                raise
    return {"status": "retry_required"}


def confirm_delivery(delivery_id, recipient_id, quantity, donor_id, driver_id, dispatch_id):
    if int(quantity) <= 0:
        raise ValueError("quantity must be greater than zero")
    donor_table = ddb.Table(DONORS)
    donor = donor_table.get_item(Key={"donor_id": donor_id}).get("Item")
    if not donor:
        return {"delivered": False, "status": "rejected", "error": f"Unknown donor: {donor_id}"}
    existing = next(
        (
            item for item in donor.get("deliveries", [])
            if item.get("delivery_id") == delivery_id
        ),
        None,
    )
    if existing:
        driver_result = _finish_driver_stop(driver_id, dispatch_id, delivery_id)
        return {
            "delivered": True,
            "status": "already_confirmed",
            "delivery_id": delivery_id,
            "recipient_id": recipient_id,
            "quantity": int(quantity),
            "driver_status": driver_result["status"],
        }

    record = {
        "delivery_id": delivery_id,
        "recipient_id": recipient_id,
        "quantity": int(quantity),
        "driver_id": driver_id,
        "dispatch_id": dispatch_id,
        "confirmed_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    try:
        donor_table.update_item(
            Key={"donor_id": donor_id},
            UpdateExpression=(
                "SET deliveries = list_append(if_not_exists(deliveries, :empty), :record), "
                "delivery_ids = list_append(if_not_exists(delivery_ids, :empty_ids), :id) "
                "ADD meals_rescued :quantity"
            ),
            ConditionExpression=(
                "attribute_exists(donor_id) AND "
                "(attribute_not_exists(delivery_ids) OR NOT contains(delivery_ids, :delivery_id))"
            ),
            ExpressionAttributeValues={
                ":empty": [],
                ":record": [record],
                ":empty_ids": [],
                ":id": [delivery_id],
                ":quantity": int(quantity),
                ":delivery_id": delivery_id,
            },
        )
    except Exception as error:
        if getattr(error, "response", {}).get("Error", {}).get("Code") != "ConditionalCheckFailedException":
            raise
        latest = donor_table.get_item(Key={"donor_id": donor_id}).get("Item", {})
        if any(item.get("delivery_id") == delivery_id for item in latest.get("deliveries", [])):
            driver_result = _finish_driver_stop(driver_id, dispatch_id, delivery_id)
            return {
                "delivered": True,
                "status": "already_confirmed",
                "delivery_id": delivery_id,
                "recipient_id": recipient_id,
                "quantity": int(quantity),
                "driver_status": driver_result["status"],
            }
        return {"delivered": False, "status": "rejected", "error": f"Unknown donor: {donor_id}"}
    driver_result = _finish_driver_stop(driver_id, dispatch_id, delivery_id)
    return {
        "delivered": True,
        "status": "confirmed",
        "delivery_id": delivery_id,
        "recipient_id": recipient_id,
        "quantity": int(quantity),
        "driver_status": driver_result["status"],
        "confirmed_at": record["confirmed_at"],
    }


def get_impact(donor_id, period):
    donor = ddb.Table(DONORS).get_item(Key={"donor_id": donor_id}).get("Item")
    if not donor:
        return {"status": "rejected", "error": f"Unknown donor: {donor_id}"}

    records = donor.get("deliveries", [])
    if period.lower() not in ("all", "all-time", "lifetime"):
        if not re.fullmatch(r"\d{4}(?:-\d{2})?", period):
            raise ValueError("period must be 'all-time', YYYY, or YYYY-MM")
        records = [
            record for record in records
            if record.get("confirmed_at", "").startswith(period)
        ]

    portions = sum(int(record.get("quantity", 0)) for record in records)
    factors = _kb_impact_factors()
    result = {
        "donor_id": donor_id,
        "period": period,
        "meals_rescued": portions,
        "cost_avoided": round(portions * factors["cost_per_meal"], 2),
        "co2_avoided_kg": round(portions * factors["co2_kg_per_meal"], 2),
        "kb_source": "live",
    }
    if factors["water_l_per_meal"] is not None:
        result["water_avoided_l"] = round(portions * factors["water_l_per_meal"], 2)
    return result

def check_constraints(trays, travel_times, storage_condition=None):
    """Validate food against the Knowledge Base and issue signed dispatch tokens."""
    storage_condition = _normalize_storage_condition(storage_condition)
    if storage_condition is None:
        return _storage_condition_error()

    recipients = {
        row["recipient_id"]: row for row in _scan_all(ddb.Table(RECIPIENTS))
    }
    valid = []
    refused = []

    for tray in trays:
        tray_id = tray["tray_id"]
        food_type = str(tray["food_type"])
        cooked_mins = int(tray["cooked_mins_ago"])
        dietary_info = str(tray.get("dietary_info", "")).lower()
        portions = int(tray.get("portions", 0))
        safe_mins, category = _holding_time_minutes(
            food_type,
            storage_condition,
            dietary_info,
        )
        eligible = 0
        safety_reasons = []

        for recipient_id, travel_mins in travel_times.items():
            recipient = recipients.get(recipient_id)
            if not recipient:
                continue
            recipient_needs = str(recipient.get("dietary_needs", "")).lower()
            if recipient_needs and recipient_needs not in ("none", "any"):
                if recipient_needs not in dietary_info:
                    continue
            eligible += 1
            travel_mins = max(0, float(travel_mins))
            remaining_mins = safe_mins - cooked_mins - travel_mins - 10
            if remaining_mins <= 0:
                safety_reasons.append(
                    f"{food_type.title()} cannot arrive within the {safe_mins}-minute "
                    f"Knowledge Base limit (elapsed {cooked_mins} minutes, "
                    f"travel {round(travel_mins)} minutes, plus 10-minute buffer)"
                )
                continue

            now = time.time()
            payload = {
                "tray_id": tray_id,
                "recipient_id": recipient_id,
                "food_type": food_type,
                "food_category": category,
                "portions": portions,
                "safe_until": now + (safe_mins - cooked_mins - 10) * 60,
                "expires_at": int(now) + 600,
                "nonce": secrets.token_urlsafe(12),
            }
            valid.append({
                "tray_id": tray_id,
                "recipient_id": recipient_id,
                "check_token": _encode_token_payload(payload),
                "remaining_window_mins": int(remaining_mins),
                "food_category": category,
            })

        if not any(match["tray_id"] == tray_id for match in valid):
            if safety_reasons:
                refused.append({"tray_id": tray_id, "reason": safety_reasons[0]})
            elif eligible == 0:
                refused.append({
                    "tray_id": tray_id,
                    "reason": "No recipient satisfies the recorded dietary requirements",
                })

    return {
        "valid_matches": valid,
        "refused": refused,
        "kb_source": "live",
        "tokens_issued": len(valid),
    }

def send_notification(recipient_id, trays, eta_mins, language="en"):
    """Send notification to recipient in their language with allergen disclosure.
    
    Args:
        recipient_id: Recipient identifier
        trays: [{"tray_id", "food_type", "portions", "allergens"}]
        eta_mins: Estimated arrival time in minutes
        language: "en" or "ar"
    
    Returns:
        {"notification_id", "recipient_id", "language", "sent_at", "message"}
    """
    recipients = {
        row["recipient_id"]: row for row in _scan_all(ddb.Table(RECIPIENTS))
    }
    recipient = recipients.get(recipient_id, {})
    if not recipient:
        return {"status": "rejected", "error": f"Unknown recipient: {recipient_id}"}
    recipient_name = recipient.get("name", recipient_id)
    
    # Build message
    items_list = []
    for tray in trays:
        food = tray.get("food_type", "")
        portions = tray.get("portions", 0)
        allergens = tray.get("allergens", [])
        
        if language == "ar":
            item_text = f"{portions} حصة {food}"
            if allergens:
                allergen_ar = ", ".join(allergens)
                item_text += f" (يحتوي على: {allergen_ar})"
        else:
            item_text = f"{portions} portions {food}"
            if allergens:
                allergen_list = ", ".join(allergens)
                item_text += f" (contains: {allergen_list})"
        items_list.append(item_text)
    
    if language == "ar":
        message = f"مرحباً {recipient_name}،\n\nتوصيل طعام قادم في {eta_mins} دقيقة:\n" + "\n".join(f"• {item}" for item in items_list)
        message += f"\n\nوقت الوصول المتوقع: {eta_mins} دقيقة"
    else:
        message = f"Hello {recipient_name},\n\nFood delivery arriving in {eta_mins} minutes:\n" + "\n".join(f"• {item}" for item in items_list)
        message += f"\n\nEstimated arrival: {eta_mins} minutes"
    
    sent_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
    notification_id = sns.publish(
        TopicArn=ALERTS,
        Subject=f"WasteNot delivery alert for {recipient_id}"[:100],
        Message=message,
        MessageAttributes={
            "recipient_id": {"DataType": "String", "StringValue": recipient_id},
            "language": {"DataType": "String", "StringValue": language},
        },
    )["MessageId"]
    return {
        "notification_id": notification_id,
        "recipient_id": recipient_id,
        "recipient_name": recipient_name,
        "language": language,
        "sent_at": sent_at,
        "message": message,
        "items": items_list,
        "eta_mins": eta_mins,
        "status": "sent",
    }

def optimize_route(
    food_type,
    total_portions,
    location,
    dietary_info="",
    allergens=None,
    radius_km=10,
    cooked_mins_ago=0,
    storage_condition=None,
):
    """Split a large donation across multiple recipients with allergen awareness.

    Flow:
    1. Loop find_matches, excluding used and allergen-conflicting recipients
    2. For each candidate, verify allergen compatibility before allocating
    3. After all placements found, call check_constraints for token issuance
    4. If check_constraints refuses a placement (allergen/safety), remove it and add portions back
    5. Return final placements with check tokens, refused NGOs, allergen conflicts, and summary

    Args:
        food_type: Type of food
        total_portions: Total portions to place
        location: Pickup location string
        dietary_info: Dietary attributes (e.g. "halal", "vegetarian")
        allergens: List of allergens in the food (e.g. ["cashews", "dairy"])
        radius_km: Initial search radius in km
        cooked_mins_ago: Minutes since cooked (for safety check and token issuance)

    Returns:
        {placements, refused_ngos, allergen_conflicts, total_placed, unplaced,
         check_tokens_issued, passes, search_radius_km, minutes_remaining_safe, message}
    """
    storage_condition = _normalize_storage_condition(storage_condition)
    if storage_condition is None:
        return _storage_condition_error()

    if allergens is None:
        allergens = []
    allergens_lower = [str(a).strip().lower() for a in allergens if str(a).strip()]

    remaining = int(total_portions)
    placements = []
    refused_ngos = []
    allergen_conflicts = []
    used_recipients = set()
    current_radius = float(radius_km)
    passes = 0
    max_passes = 6

    safe_mins, _ = _holding_time_minutes(food_type, storage_condition, dietary_info)
    minutes_remaining = safe_mins - int(cooked_mins_ago)

    # Load all recipient data for allergen restriction checks
    all_recipients = {
        r["recipient_id"]: r for r in _scan_all(ddb.Table(RECIPIENTS))
    }

    def _has_allergen_conflict(recipient_id):
        """Check if recipient's restrictions conflict with food allergens.
        Returns (conflict: bool, reason: str|None)
        """
        rec = all_recipients.get(recipient_id, {})
        # Missing allergen data is unknown, not evidence that a recipient is safe.
        if allergens_lower:
            raw_restrictions = rec.get("allergen_restrictions")
            if isinstance(raw_restrictions, list):
                restriction_values = [
                    str(value).strip().lower()
                    for value in raw_restrictions
                    if str(value).strip()
                ]
                if not restriction_values:
                    return True, (
                        f"{rec.get('name', recipient_id)} has no explicit allergen profile; "
                        "compatibility is unknown"
                    )
                restrictions = ", ".join(restriction_values)
            elif isinstance(raw_restrictions, str) and raw_restrictions.strip():
                restrictions = raw_restrictions.strip().lower()
            else:
                return True, (
                    f"{rec.get('name', recipient_id)} has no explicit allergen profile; "
                    "compatibility is unknown"
                )
            if restrictions not in ("none", "no restrictions", "no known allergies"):
                for allergen in allergens_lower:
                    terms = (allergen,) + ALLERGEN_RESTRICTION_ALIASES.get(allergen, ())
                    if any(
                        re.search(rf"\b{re.escape(term)}\b", restrictions)
                        for term in terms
                    ):
                        return True, f"{rec.get('name', recipient_id)} has restriction against '{allergen}'"
        # Check dietary_needs for implied allergen restrictions
        dietary = str(rec.get("dietary_needs", "")).lower()
        nut_allergens = {"cashews", "peanuts", "nuts", "almonds", "pistachios", "walnuts", "tree nuts"}
        dairy_allergens = {"dairy", "milk", "cheese", "cream", "butter", "lactose"}
        if any(x in dietary for x in ("nut-free", "nut free", "no nuts")):
            for allergen in allergens_lower:
                if allergen in nut_allergens:
                    return True, f"{rec.get('name', recipient_id)} is nut-free, food contains '{allergen}'"
        if any(x in dietary for x in ("dairy-free", "dairy free", "vegan", "no dairy")):
            for allergen in allergens_lower:
                if allergen in dairy_allergens:
                    return True, f"{rec.get('name', recipient_id)} is dairy-free, food contains '{allergen}'"
        return False, None

    while remaining > 0 and passes < max_passes:
        passes += 1
        result = find_matches(
            food_type=food_type,
            quantity=remaining,
            location=location,
            radius_km=current_radius,
            dietary_info=dietary_info
        )
        candidates = result.get("candidates", [])
        fresh = [c for c in candidates if c["recipient_id"] not in used_recipients]

        if not fresh:
            if current_radius < 30:
                current_radius *= 1.5
                continue
            break  # exhausted all options

        placed_this_pass = False
        for candidate in fresh:
            if remaining <= 0:
                break
            recipient_id = candidate["recipient_id"]

            # Allergen conflict check before allocation
            conflict, conflict_reason = _has_allergen_conflict(recipient_id)
            if conflict:
                allergen_conflicts.append({
                    "recipient_id": recipient_id,
                    "name": candidate.get("name", recipient_id),
                    "reason": conflict_reason
                })
                used_recipients.add(recipient_id)  # skip this NGO in future passes
                continue

            capacity = int(candidate.get("need") or remaining)
            allocated = min(remaining, capacity)
            placements.append({
                "recipient_id": recipient_id,
                "name": candidate.get("name", recipient_id),
                "portions": allocated,
                "distance_km": candidate.get("distance_km"),
                "travel_time_mins": candidate.get("travel_time_mins"),
                "dietary_needs": candidate.get("dietary_needs", "any"),
                "allergen_safe": True
            })
            used_recipients.add(recipient_id)
            remaining -= allocated
            placed_this_pass = True

        if not placed_this_pass:
            if current_radius < 30:
                current_radius *= 1.5
            else:
                break

    # Validate all placements with check_constraints for HMAC token issuance
    check_tokens_issued = 0
    if placements:
        trays = [{
            "tray_id": f"T-{p['recipient_id']}",
            "food_type": food_type,
            "cooked_mins_ago": int(cooked_mins_ago),
            "dietary_info": dietary_info,
            "allergens": allergens,
            "portions": p["portions"]
        } for p in placements]
        travel_times = {}
        for p in placements:
            travel_times[p["recipient_id"]] = p["travel_time_mins"]

        constraint_result = check_constraints(
            trays=trays,
            travel_times=travel_times,
            storage_condition=storage_condition,
        )

        # Attach tokens and remove any check_constraints refusals
        valid_pairs = {
            (v["tray_id"], v["recipient_id"]): v
            for v in constraint_result.get("valid_matches", [])
        }
        final_placements = []
        for p in placements:
            tray_id = f"T-{p['recipient_id']}"
            key = (tray_id, p["recipient_id"])
            if key in valid_pairs:
                p["check_token"] = valid_pairs[key]["check_token"]
                p["remaining_window_mins"] = valid_pairs[key].get("remaining_window_mins")
                check_tokens_issued += 1
                final_placements.append(p)
            else:
                # check_constraints refused — log it and return portions to unplaced pool
                for ref in constraint_result.get("refused", []):
                    if ref["tray_id"] == tray_id:
                        refused_ngos.append({
                            "recipient_id": p["recipient_id"],
                            "name": p["name"],
                            "portions": p["portions"],
                            "reason": ref["reason"]
                        })
                remaining += p["portions"]
        placements = final_placements

    total_placed = int(total_portions) - remaining

    # Build summary message
    if remaining == 0:
        msg = f"All {total_portions} portions placed across {len(placements)} recipient(s) in {passes} pass(es)."
    else:
        msg = (
            f"{total_placed}/{total_portions} portions placed across {len(placements)} recipient(s). "
            f"{remaining} portions unplaced (no suitable recipients within {current_radius:.0f} km)."
        )
    if allergen_conflicts:
        names = ", ".join(c["name"] for c in allergen_conflicts)
        msg += f" Allergen conflicts excluded: {names}."
    if refused_ngos:
        names = ", ".join(r["name"] for r in refused_ngos)
        msg += f" Safety-refused NGOs: {names}."
    if minutes_remaining < 60:
        msg += f" ⚠️ URGENT: only {minutes_remaining} minutes of safe window remaining — dispatch immediately."

    return {
        "placements": placements,
        "refused_ngos": refused_ngos,
        "allergen_conflicts": allergen_conflicts,
        "total_placed": total_placed,
        "unplaced": remaining,
        "check_tokens_issued": check_tokens_issued,
        "passes": passes,
        "search_radius_km": round(current_radius, 1),
        "minutes_remaining_safe": minutes_remaining,
        "message": msg
    }


TOOLS = {
    "score_urgency": score_urgency,
    "register_surplus": register_surplus,
    "find_matches": find_matches,
    "dispatch_driver": dispatch_driver,
    "confirm_delivery": confirm_delivery,
    "get_impact": get_impact,
    "check_constraints": check_constraints,
    "send_notification": send_notification,
    "optimize_route": optimize_route,
}
