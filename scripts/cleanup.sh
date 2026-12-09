#!/usr/bin/env bash
# Mission 5 in real life: delete everything when you're done so nothing keeps billing.
set -euo pipefail
cd "$(dirname "$0")/../infra"
echo "This deletes ALL Azure resources for The Vault (app, registry, storage, logs)."
read -r -p "Type 'delete' to continue: " answer
[ "$answer" = "delete" ] || { echo "Cancelled."; exit 1; }
terraform destroy
