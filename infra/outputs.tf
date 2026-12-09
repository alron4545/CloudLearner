output "app_url" {
  description = "Public HTTPS address of The Vault."
  value       = "https://${azurerm_container_app.this.ingress[0].fqdn}"
}

output "resource_group" {
  value = azurerm_resource_group.this.name
}

output "container_app_name" {
  value = azurerm_container_app.this.name
}

output "acr_name" {
  value = azurerm_container_registry.this.name
}

output "acr_login_server" {
  value = azurerm_container_registry.this.login_server
}

output "storage_account_name" {
  value = azurerm_storage_account.this.name
}

output "storage_table_endpoint" {
  value = azurerm_storage_account.this.primary_table_endpoint
}

output "app_identity_client_id" {
  value = azurerm_user_assigned_identity.app.client_id
}

output "log_analytics_workspace_id" {
  description = "Workspace (customer) ID, for `az monitor log-analytics query`."
  value       = azurerm_log_analytics_workspace.this.workspace_id
}

# Copy these into GitHub: Settings > Secrets and variables > Actions.
# They are IDs, not passwords, but keeping them as secrets hides them from logs.
output "github_secrets" {
  value = {
    AZURE_CLIENT_ID       = azurerm_user_assigned_identity.github.client_id
    AZURE_TENANT_ID       = data.azurerm_client_config.current.tenant_id
    AZURE_SUBSCRIPTION_ID = var.subscription_id
  }
}

output "github_variables" {
  value = {
    ACR_NAME           = azurerm_container_registry.this.name
    CONTAINER_APP_NAME = azurerm_container_app.this.name
    RESOURCE_GROUP     = azurerm_resource_group.this.name
  }
}

output "admin_url" {
  description = "Teacher analytics dashboard (username: admin)."
  value       = "https://${azurerm_container_app.this.ingress[0].fqdn}/admin/"
}

output "admin_password" {
  description = "Password for the analytics dashboard. Shown only with: terraform output -raw admin_password"
  value       = random_password.admin.result
  sensitive   = true
}
