# Monitoring, logs and troubleshooting

The Vault is a running web app, so it ships with four layers of observability.

| Layer | What it tells you | Where to look |
|---|---|---|
| Health endpoints | `/healthz`: is the web server up? `/readyz`: can it reach Table Storage? | Browser, `curl`, the CI smoke test |
| Structured logs | One JSON line per request (`method`, `path`, `status`, `duration_ms`) and per game event (`player_started`, `mission_submitted`, `ending_chosen`) | Log Analytics → `ContainerAppConsoleLogs_CL` |
| Application Insights | Request rates, response times, failed requests, exceptions with stack traces, calls to Table Storage | Portal → Application Insights → `appi-vault-dev` |
| Alerts | Email when there are more than 5 HTTP 5xx errors in 5 minutes, and budget emails at 80% / 100% | Your inbox (set `alert_email` in `terraform.tfvars`) |

Players are identified only by a random ID in logs. Nicknames are never logged.

## Live log stream

```bash
az containerapp logs show -n ca-vault-dev -g rg-vault-dev --follow --format text
```

## KQL queries (Portal → Log Analytics workspace `log-vault-dev` → Logs)

Recent requests, slowest first:

```kusto
ContainerAppConsoleLogs_CL
| where ContainerAppName_s == "ca-vault-dev"
| extend log = parse_json(Log_s)
| where log.message == "request"
| project TimeGenerated, method = tostring(log.method), path = tostring(log.path),
          status = toint(log.status), ms = todouble(log.duration_ms)
| order by ms desc
| take 50
```

Server errors in the last 24 hours:

```kusto
ContainerAppConsoleLogs_CL
| where TimeGenerated > ago(24h)
| extend log = parse_json(Log_s)
| where toint(log.status) >= 500 or log.level == "ERROR"
| project TimeGenerated, log.path, log.status, log.message, log.exception
```

Which missions are hardest? (pass rate per mission)

```kusto
ContainerAppConsoleLogs_CL
| extend log = parse_json(Log_s)
| where log.message == "mission_submitted"
| summarize attempts = count(), passes = countif(tobool(log.passed)) by mission = toint(log.mission)
| extend pass_rate = round(100.0 * passes / attempts, 1)
| order by mission asc
```

Application Insights view of failures (same workspace):

```kusto
AppRequests
| where Success == false
| summarize count() by Name, ResultCode
```

Exceptions with stack traces:

```kusto
AppExceptions
| project TimeGenerated, ProblemId, OuterMessage, Details
| order by TimeGenerated desc
```

## Troubleshooting guide

| Symptom | Likely cause | How to confirm / fix |
|---|---|---|
| `/readyz` returns 503, logs show `AuthorizationPermissionMismatch` | The app identity's **Storage Table Data Contributor** role hasn't propagated yet (it can take a few minutes after `terraform apply`) | Wait 5 minutes, then check Portal → storage account → Access control (IAM) → Role assignments |
| Revision stuck "Activating", image pull errors | **AcrPull** missing, or the image tag doesn't exist | `az containerapp revision list -n ca-vault-dev -g rg-vault-dev -o table`; check the registry has the tag |
| Deploy job: `AuthorizationFailed ... does not have authorization to perform action 'X'` | The custom "Vault Deployer" role is missing a permission the Azure CLI needs | Add action `X` to `azurerm_role_definition.deployer` in `infra/identity.tf` and `terraform apply` |
| Deploy job: `AADSTS700213: No matching federated identity record` | The workflow isn't running on the branch/repo in the federated credential | Check `github_repo` / `github_branch` match exactly (case-sensitive). If the error's subject looks like `repo:owner@123/name@456:...`, GitHub is using its newer ID-based format: copy that subject into `github_oidc_subject` in `terraform.tfvars` and `terraform apply` |
| First page load takes ~10 seconds | Scale-to-zero cold start (`min_replicas = 0`). Expected, and it saves money | Set `min_replicas = 1` if you're demoing live |
| "Your form expired" | The CSRF token didn't match, usually after the app restarted without a stable secret key | In Azure the key comes from the `flask-secret-key` secret, so this should only happen locally |
