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
    
    raw_payload = response['Payload'].read()
    print(f"  Raw response: {raw_payload[:200]}")
    
    try:
        result = json.loads(raw_payload)
        return result
    except:
        return {"error": "Failed to parse response", "raw": str(raw_payload)}

# Test dispatch with no tokens
print("Test: dispatch_driver with no tokens")
result = invoke_tool("dispatch_driver", pickup="Cedar Ave", drops=[{"recipient_id": "REC-01", "tray_ids": ["A"], "check_tokens": []}])
print(f"  Parsed result: {result}")

# Test check_constraints
print("\nTest: check_constraints")
trays = [{"tray_id": "A", "food_type": "chicken biryani", "cooked_mins_ago": 45, "dietary_info": "halal", "portions": 25}]
result = invoke_tool(
    "check_constraints",
    trays=trays,
    travel_times={"REC-01": 8},
    storage_condition="room_temp",
)
print(f"  Parsed result keys: {result.keys() if isinstance(result, dict) else 'not a dict'}")
if isinstance(result, dict):
    print(f"  Valid matches: {len(result.get('valid_matches', []))}")
    print(f"  Refused: {len(result.get('refused', []))}")
