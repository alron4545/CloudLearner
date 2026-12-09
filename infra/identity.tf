# ---------------------------------------------------------------------------
# Identities and permissions (least privilege)
#
#   id-<name>-app     -> the running app. Can pull its image and read/write the
#                        progress table. Nothing else.
#   id-<name>-github  -> GitHub Actions. Can push images and update the one
#                        container app. Signs in with OIDC: no stored password.
# ---------------------------------------------------------------------------

resource "azurerm_user_assigned_identity" "app" {
  name                = "id-${local.name}-app"
  location            = azurerm_resource_group.this.location
  resource_group_name = azurerm_resource_group.this.name
  tags                = local.tags
}

resource "azurerm_user_assigned_identity" "github" {
  name                = "id-${local.name}-github"
  location            = azurerm_resource_group.this.location
  resource_group_name = azurerm_resource_group.this.name
  tags                = local.tags
}

# Trust GitHub: only workflows from this repo, on this branch, can sign in as
# the GitHub identity. GitHub proves who it is with a short-lived OIDC token,
# so there is no client secret to store or leak.
# GitHub may send either the classic subject (repo:owner/name:...) or a newer one
# that includes numeric owner/repo IDs (repo:owner@123/name@456:...). Override
# with var.github_oidc_subject if Azure reports a subject mismatch.
locals {
  github_oidc_subject = var.github_oidc_subject != "" ? var.github_oidc_subject : "repo:${var.github_repo}:ref:refs/heads/${var.github_branch}"
}

resource "azurerm_federated_identity_credential" "github_branch" {
  name                = "github-${var.github_branch}"
  resource_group_name = azurerm_resource_group.this.name
  parent_id           = azurerm_user_assigned_identity.github.id
  audience            = ["api://AzureADTokenExchange"]
  issuer              = "https://token.actions.githubusercontent.com"
  subject             = local.github_oidc_subject
}

# ---------------------------------------------------------------- app identity

resource "azurerm_role_assignment" "app_acr_pull" {
  scope                = azurerm_container_registry.this.id
  role_definition_name = "AcrPull"
  principal_id         = azurerm_user_assigned_identity.app.principal_id
  principal_type       = "ServicePrincipal"
  description          = "App can download its own container image."
}

resource "azurerm_role_assignment" "app_tables" {
  scope                = azurerm_storage_account.this.id
  role_definition_name = "Storage Table Data Contributor"
  principal_id         = azurerm_user_assigned_identity.app.principal_id
  principal_type       = "ServicePrincipal"
  description          = "App can read and write player progress. No blob, queue or management access."
}

# Scoped to the ONE sandbox container, not the whole storage account. The app
# can't read or write any other container, now or in the future.
resource "azurerm_role_assignment" "app_sandbox_blobs" {
  scope                = "${azurerm_storage_account.this.id}/blobServices/default/containers/${azurerm_storage_container.sandbox.name}"
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = azurerm_user_assigned_identity.app.principal_id
  principal_type       = "ServicePrincipal"
  description          = "App can upload, read and delete sandbox photos in the sandbox container only."
}

# ------------------------------------------------------------- GitHub identity

resource "azurerm_role_assignment" "github_acr_push" {
  scope                = azurerm_container_registry.this.id
  role_definition_name = "AcrPush"
  principal_id         = azurerm_user_assigned_identity.github.principal_id
  principal_type       = "ServicePrincipal"
  description          = "CI can upload new container images."
}

# A custom role with only the permissions needed to roll out a new image.
# Compare with the built-in "Contributor" role, which could delete everything.
resource "azurerm_role_definition" "deployer" {
  name        = "Vault Deployer (${local.name}-${random_string.suffix.result})"
  scope       = azurerm_resource_group.this.id
  description = "Can update the image of container apps in this resource group, and nothing else."

  permissions {
    actions = [
      "Microsoft.Resources/subscriptions/resourceGroups/read",
      "Microsoft.ContainerRegistry/registries/read",
      "Microsoft.App/containerApps/read",
      "Microsoft.App/containerApps/write",
      "Microsoft.App/containerApps/listSecrets/action",
      "Microsoft.App/containerApps/*/read",
      "Microsoft.App/managedEnvironments/read",
      "Microsoft.App/managedEnvironments/join/action",
      "Microsoft.App/locations/*/read",
      "Microsoft.ManagedIdentity/userAssignedIdentities/read",
      "Microsoft.ManagedIdentity/userAssignedIdentities/assign/action",
    ]
    not_actions = []
  }

  assignable_scopes = [azurerm_resource_group.this.id]
}

resource "azurerm_role_assignment" "github_deployer" {
  scope              = azurerm_resource_group.this.id
  role_definition_id = azurerm_role_definition.deployer.role_definition_resource_id
  principal_id       = azurerm_user_assigned_identity.github.principal_id
  principal_type     = "ServicePrincipal"
  description        = "CI can roll out new versions of the app."
}

# ------------------------------------------------------------- you (optional)

resource "azurerm_role_assignment" "developer_tables" {
  count                = var.grant_current_user_table_access ? 1 : 0
  scope                = azurerm_storage_account.this.id
  role_definition_name = "Storage Table Data Contributor"
  principal_id         = data.azurerm_client_config.current.object_id
  description          = "Lets the developer run the app locally against the real table and browse it in the portal."
}

resource "azurerm_role_assignment" "developer_sandbox_blobs" {
  count                = var.grant_current_user_table_access ? 1 : 0
  scope                = "${azurerm_storage_account.this.id}/blobServices/default/containers/${azurerm_storage_container.sandbox.name}"
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = data.azurerm_client_config.current.object_id
  description          = "Lets the developer browse sandbox photos in the portal's Storage browser."
}
