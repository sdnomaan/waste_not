import json, base64, boto3

lambda_client = boto3.client('lambda', region_name='us-west-2')

def invoke_tool(tool_name, **params):
    payload = json.dumps(params)
    ctx = base64.b64encode(json.dumps({"custom": {"bedrockAgentCoreToolName": f"wastenot___{tool_name}"}}).encode()).decode()
    return json.loads(lambda_client.invoke(FunctionName="workshop-wastenot-tools", Payload=payload, ClientContext=ctx)['Payload'].read())

# Generate tokens for Tray B (veg rice) which matches both REC-02 (low-salt) and REC-03 (vegetarian)
print("Test 3c: Token Reuse Detection")
print("=" * 60)
trays = [{"tray_id": "B", "food_type": "vegetable rice", "cooked_mins_ago": 40, "dietary_info": "low-salt vegetarian", "portions": 15}]
result = invoke_tool(
    "check_constraints",
    trays=trays,
    travel_times={"REC-02": 10, "REC-03": 15},
    storage_condition="room_temp",
)
print(f"Tokens issued: {result.get('tokens_issued')}")

matches = {m["recipient_id"]: m for m in result.get("valid_matches", [])}
if len(matches) >= 2:
    rec02_token = matches["REC-02"]["check_token"]
    print(f"\nToken for REC-02: {rec02_token[:20]}...")
    
    # Try to use REC-02's token for REC-03 (should be rejected)
    dispatch = invoke_tool("dispatch_driver", pickup="Cedar", drops=[{"recipient_id": "REC-03", "tray_ids": ["B"], "check_tokens": [rec02_token]}])
    print(f"\nUsing REC-02 token for REC-03:")
    print(f"Status: {dispatch['status']}")
    print(f"Error: {dispatch.get('error', 'N/A')[:70]}")
else:
    print(f"Only {len(matches)} match(es) generated, need 2 for reuse test")
