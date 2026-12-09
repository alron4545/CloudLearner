# Screenshot checklist

The `app/` folder has screenshots of the game from a local run. Add these from **your own** Azure deployment (file names match the README table):

| File | How to capture it |
|---|---|
| `01-terraform-apply.png` | Terminal showing `Apply complete!` and the outputs |
| `02-resource-group.png` | Portal → Resource groups → `rg-vault-dev` (all resources listed) |
| `03-iam-roles.png` | Portal → `rg-vault-dev` → Access control (IAM) → Role assignments |
| `04-custom-role.png` | IAM → Roles → "Vault Deployer…" → Permissions |
| `05-federated-credential.png` | Managed identity `id-vault-dev-github` → Federated credentials |
| `06-storage-keys-disabled.png` | Storage account → Configuration → "Allow storage account key access: Disabled" |
| `07-pipeline.png` | GitHub → Actions → a green CI/CD run showing all 5 jobs |
| `08-smoke-test.png` | The deploy job's "Smoke test the live app" step output |
| `09-live-app.png` | The game open in a browser on its `azurecontainerapps.io` address |
| `10-log-analytics.png` | Log Analytics → Logs with one of the KQL queries from `docs/observability.md` |
| `11-app-insights.png` | Application Insights → Overview or Failures |
| `12-table-storage.png` | Storage account → Storage browser → Tables → `progress` (nicknames only, no real names) |

Before taking screenshots, hide anything sensitive: subscription IDs are fine, but never show keys, connection strings or the Flask secret.
