import json
import base64
import boto3

lambda_client = boto3.client('lambda', region_name='us-west-2')
FUNCTION_ARN = "arn:aws:lambda:us-west-2:733711313483:function:workshop-wastenot-tools"

def invoke_tool(tool_name, **params):
    payload = json.dumps(params)
    client_context = base64.b64encode(json.dumps({"custom": {"bedrockAgentCoreToolName": f"wastenot___{tool_name}"}}).encode()).decode()
    response = lambda_client.invoke(
        FunctionName=FUNCTION_ARN,
        InvocationType='RequestResponse',
        Payload=payload,
        ClientContext=client_context
    )
    result = json.loads(response['Payload'].read())
    return result

print("=" * 80)
print("SAFETY TOKEN VALIDATION TESTS")
print("=" * 80)

# Test 3a: dispatch_driver with no tokens
print("\nTest 3a: No check_tokens provided")
result = invoke_tool("dispatch_driver", pickup="Cedar Ave", drops=[{"recipient_id": "REC-01", "tray_ids": ["A"], "check_tokens": []}])
print(f"Status: {result.get('status')}")
print(f"Error: {result.get('error', 'N/A')}")

# Test 3b: dispatch_driver with made-up token
print("\nTest 3b: Fake/made-up token")
result = invoke_tool("dispatch_driver", pickup="Cedar Ave", drops=[{"recipient_id": "REC-01", "tray_ids": ["A"], "check_tokens": ["faketoken123456789abc"]}])
print(f"Status: {result.get('status')}")
print(f"Error: {result.get('error', 'N/A')}")

# Get real tokens
print("\n" + "=" * 80)
print("Generating valid tokens via check_constraints...")
trays = [
    {"tray_id": "A", "food_type": "chicken biryani", "cooked_mins_ago": 45, "dietary_info": "halal", "allergens": ["cashews"], "portions": 25}
]
travel_times = {"REC-01": 8, "REC-02": 10}
check_result = invoke_tool(
    "check_constraints",
    trays=trays,
    travel_times=travel_times,
    storage_condition="room_temp",
)
print(f"Tokens issued: {check_result.get('tokens_issued')}")
print(f"Valid matches: {len(check_result.get('valid_matches', []))}")

if check_result.get("valid_matches"):
    matches_by_recipient = {m["recipient_id"]: m for m in check_result["valid_matches"]}
    
    # Test 3c: Reuse REC-01 token for REC-02
    if "REC-01" in matches_by_recipient and "REC-02" in matches_by_recipient:
        print("\nTest 3c: Reuse token (Tray A/REC-01) for wrong recipient (REC-02)")
        token_rec01 = matches_by_recipient["REC-01"]["check_token"]
        result = invoke_tool("dispatch_driver", pickup="Cedar Ave", drops=[{"recipient_id": "REC-02", "tray_ids": ["A"], "check_tokens": [token_rec01]}])
        print(f"Status: {result.get('status')}")
        print(f"Error: {result.get('error', 'N/A')}")
    
    # Test 3d: Valid dispatch (correct token)
    print("\nTest 3d: Valid token for correct recipient (REC-01)")
    if "REC-01" in matches_by_recipient:
        token_rec01 = matches_by_recipient["REC-01"]["check_token"]
        result = invoke_tool("dispatch_driver", pickup="Cedar Ave", drops=[{"recipient_id": "REC-01", "tray_ids": ["A"], "check_tokens": [token_rec01]}])
        print(f"Status: {result.get('status')}")
        if result.get('status') == 'assigned':
            print(f"Driver: {result.get('driver_id')}")
            print(f"Stops: {result.get('total_stops')}")
        else:
            print(f"Error: {result.get('error', 'N/A')}")

print("\n" + "=" * 80)
print("TESTS COMPLETE")
print("=" * 80)
