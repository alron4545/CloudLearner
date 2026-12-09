#!/usr/bin/env bash
# Copies the Terraform outputs into your GitHub repo's Actions secrets and variables,
# so the pipeline can deploy. Needs: terraform (already applied) and the GitHub CLI (gh auth login).
#
# Usage: ./scripts/connect-github.sh owner/repo
set -euo pipefail

REPO="${1:?Usage: $0 owner/repo}"
cd "$(dirname "$0")/../infra"

secret() { terraform output -json github_secrets | python3 -c "import json,sys; print(json.load(sys.stdin)['$1'])"; }
var()    { terraform output -json github_variables | python3 -c "import json,sys; print(json.load(sys.stdin)['$1'])"; }

for name in AZURE_CLIENT_ID AZURE_TENANT_ID AZURE_SUBSCRIPTION_ID; do
  secret "$name" | gh secret set "$name" --repo "$REPO"
  echo "secret   $name set"
done

for name in ACR_NAME CONTAINER_APP_NAME RESOURCE_GROUP; do
  gh variable set "$name" --repo "$REPO" --body "$(var "$name")"
  echo "variable $name set"
done

echo "Done. Push to main (or re-run the CI/CD workflow) to deploy."
