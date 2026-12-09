# Azure Table Storage holds player progress (nickname, badges, chosen ending).
resource "azurerm_storage_account" "this" {
  name                     = "st${local.compact}"
  resource_group_name      = azurerm_resource_group.this.name
  location                 = azurerm_resource_group.this.location
  account_tier             = "Standard"
  account_replication_type = "LRS"

  min_tls_version                 = "TLS1_2"
  https_traffic_only_enabled      = true
  allow_nested_items_to_be_public = false # Mission 4: nothing in here can ever be made public
  shared_access_key_enabled       = false # no account keys to leak; identities only
  default_to_oauth_authentication = true

  tags = local.tags
}
# The "progress" table itself is created by the app on startup (it has permission
# to do that through its managed identity), so Terraform doesn't need data access.
