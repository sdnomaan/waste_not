# WasteNot Agent - Quick Reference

## Essential Commands

### Invoke Agent
```bash
cd AgentCoreProject

# Simple query
agentcore invoke --runtime WasteNotAgent --payload '{"prompt": "We have 40 portions of halal chicken biryani at Cedar Avenue. Who should get it?", "actor_id": "DON-01"}'

# Full workflow
agentcore invoke --runtime WasteNotAgent --payload '{"prompt": "I am donor DON-01. We have 40 portions of halal chicken biryani at the hotel on Cedar Avenue, good until 11pm. List it, match the best recipients within 5 km, and dispatch a driver.", "actor_id": "DON-01"}'
```

### Check Status
```bash
agentcore status
```

### View Logs
```bash
agentcore logs runtime --name WasteNotAgent --since 30m
agentcore logs runtime --name WasteNotAgent --since 1h --tail
```

### View Traces
```bash
agentcore traces runtime list --name WasteNotAgent --since 30m
agentcore traces runtime get <trace-id> --name WasteNotAgent
```

### Local Development
```bash
agentcore dev                      # Run locally with hot reload
agentcore dev --mode browser       # Open Agent Inspector
```

### Deploy Changes
```bash
agentcore deploy
```

---

## Key Resources

### Runtime
- **Name**: WasteNotAgent
- **ID**: `AgentCoreProject_default_WasteNotAgent-og6CI33lBm`
- **Model**: us.anthropic.claude-sonnet-5-5

### Memory
- **Name**: wastenot_memory
- **ID**: `AgentCoreProject_default_wastenot_memory-mqmaVWFid0`

### Gateway
- **Name**: workshop-gateway
- **URL**: `https://agentcoreproject-default-workshop-gateway-noyzvgtsag.gateway.bedrock-agentcore.us-west-2.amazonaws.com/mcp`

---

## Available Tools

1. **register_surplus** - List surplus food
2. **find_matches** - Find nearby recipients (excludes dietary conflicts)
3. **dispatch_driver** - Assign driver for pickup/delivery
4. **confirm_delivery** - Confirm delivery and update impact
5. **get_impact** - Get donor's impact metrics

---

## AWS Resources

### DynamoDB Tables
- **Recipients**: `workshop-wastenot-recipients` (3 recipients)
- **Donors**: Retrieved from SSM `/app/workshop/wastenot/donors-table`
- **Drivers**: Retrieved from SSM `/app/workshop/wastenot/drivers-table`

### Knowledge Base
- **ID**: `YQZUGLOFVT`
- **SSM**: `/app/workshop/wastenot/knowledge-base-id`

### Test Recipients
- **REC-01**: Cedar Avenue Shelter (halal, 40 capacity, 25 need) @ 24.7205, 46.6815
- **REC-02**: Elderly Home (low-salt, 20 capacity, 15 need) @ 24.7150, 46.6700
- **REC-03**: Community Fridge (vegetarian, 15 capacity, 10 need) @ 24.7300, 46.6900

---

## Common Tasks

### Query Knowledge Base
```bash
aws bedrock-agent-runtime retrieve \
  --knowledge-base-id YQZUGLOFVT \
  --retrieval-query text="safe holding time for cooked rice" \
  --region us-west-2 \
  --no-cli-pager
```

### Scan Recipients Table
```bash
TABLE=$(aws ssm get-parameter --name /app/workshop/wastenot/recipients-table --query 'Parameter.Value' --output text --region us-west-2 --no-cli-pager)
aws dynamodb scan --table-name $TABLE --region us-west-2 --no-cli-pager
```

### Check AWS Identity
```bash
aws sts get-caller-identity
```

---

## Project Structure

```
AgentCoreProject/
├── agentcore/
│   ├── agentcore.json          # Main config
│   ├── aws-targets.json        # Deployment targets
│   └── .env.local              # Local secrets
├── app/WasteNotAgent/
│   ├── main.py                 # Agent code
│   └── pyproject.toml          # Dependencies
├── lambda_functions/wastenot/
│   └── handler.py              # Tool implementations
└── tool_specs/
    └── wastenot.json           # Tool schemas
```

---

## Troubleshooting

### Agent not calling tools?
1. Check tools in `agentcore/agentcore.json` under gateway targets
2. Redeploy: `agentcore deploy`
3. Verify tool descriptions are specific

### AccessDenied errors?
1. Check memory is declared in `agentcore.json`
2. Verify runtime has environment variables
3. Redeploy to grant permissions

### Gateway 401/403?
1. Verify OAuth credential in `agentcore.json`
2. Check client ID matches Cognito
3. Ensure secret is in Identity, not env vars

### No matches found?
1. Verify recipient records have lat/lon, dietary_needs
2. Test with "Cedar Avenue" location
3. Check dietary_info matches recipient constraint

---

## URLs & Endpoints

- **Gateway**: https://agentcoreproject-default-workshop-gateway-noyzvgtsag.gateway.bedrock-agentcore.us-west-2.amazonaws.com/mcp
- **Cognito Discovery**: https://cognito-idp.us-west-2.amazonaws.com/us-west-2_fHTdiOnYk/.well-known/openid-configuration
- **Region**: us-west-2
- **Account**: 733711313483

---

## Environment Variables (Runtime)

- `BEDROCK_MODEL_ID`: us.anthropic.claude-sonnet-5-5
- `GATEWAY_SCOPE`: workshop-gateway/invoke
- `MEMORY_WASTENOT_MEMORY_ID`: AgentCoreProject_default_wastenot_memory-mqmaVWFid0
- `AGENTCORE_GATEWAY_WORKSHOP_GATEWAY_URL`: [gateway-url]
- `CREDENTIAL_WORKSHOP_GATEWAY_OAUTH_NAME`: workshop-gateway-oauth

---

## Test Prompts

### Basic Query
```
We have 40 portions of halal chicken biryani at Cedar Avenue, safe for 4 hours. Who should get it?
```

### Full Workflow
```
I am donor DON-01. We have 40 portions of halal chicken biryani at the hotel on Cedar Avenue, good until 11pm. List it, match the best recipients within 5 km, and dispatch a driver.
```

### Knowledge Base Query
```
What is the safe holding time for cooked rice dishes?
```

### Impact Query
```
Show me the impact for donor DON-01 this week.
```

---

## Next Steps

1. ✅ Agent deployed and tested
2. ⏭️ Add custom tools or enhance existing ones
3. ⏭️ Build web interface
4. ⏭️ Implement real-time notifications
5. ⏭️ Add analytics and reporting
6. ⏭️ Optimize matching algorithms

---

*Quick reference for WasteNot Agent deployment*
