# WasteNot Safety Requirements

## Credential Safety
**NEVER write to any file, steering doc, README, commit, or frontend bundle:**
- AWS credentials
- Session tokens
- Account ID: 733711313483
- Cognito client secrets
- Any IAM role ARNs with account numbers

## Account Safety
- **DO NOT** delete, modify, or overwrite anything you did not create
- **NEVER** touch workshop-wastenot-recipients table
- **NEVER** touch knowledge base YQZUGLOFVT
- **ASK** before any destructive command
- Extend existing Lambda handler, don't replace it
- Add tools to TOOLS dict, don't rebuild it

## Code Safety
- Read and verify existing code before changes
- Test changes incrementally
- Keep backup of original handler.py before modifications
- Never remove existing tools
- Never break existing invoke pattern

## Data Safety
- Use only DON-01 as actor_id (Samir)
- Use only REC-01, REC-02, REC-03 (existing recipients)
- Create new tables for notifications/tracking if needed (separate from workshop tables)
- Mock external services (don't send real SMS/email)

## Demo Safety
- Label all metrics as "workshop assumptions"
- Label "hours of calls" baseline as "illustrative assumption"
- NO data residency claims
- Be honest about unfinished features
- Clear about what's simulated vs real

## Deployment Safety
- Test locally with `agentcore dev` before deploy
- Deploy with `agentcore deploy` only
- Check logs after deploy: `agentcore logs runtime --name WasteNotAgent --since 10m`
- Verify tools work with test invoke before UI integration

## Time Safety (3 hours remaining, feature freeze 2:30)
- Phase A: 15 min (verification + spec)
- WP1 (Safety Gate): 45 min - HIGHEST PRIORITY
- WP2 (Multi-Tray): 30 min
- WP3 (Notify): 20 min
- WP4 (Photo): 20 min
- WP5 (UI): 60 min
- Testing + Polish: 20 min
- Buffer: 10 min

## Feature Scope Safety
- NO features outside the prompt
- NO extra documentation beyond Section 9 requirements
- Focus on working demo, not documentation
- If running out of time, skip WP4 (photo) - typed note is acceptable fallback
