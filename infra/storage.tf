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

# ---------------------------------------------------------------------------
# Sandbox: photos uploaded by students
# ---------------------------------------------------------------------------

# A private container: no anonymous access, ever. The app reads and writes with
# its managed identity and serves photos to their owners itself.
resource "azurerm_storage_container" "sandbox" {
  name                  = "sandbox"
  storage_account_id    = azurerm_storage_account.this.id
  container_access_type = "private"
}

# Data retention: Azure deletes every sandbox photo 1 day after upload, even if
# the app forgets. (Mission 5 + 6 in real life: don't keep what you don't need.)
resource "azurerm_storage_management_policy" "sandbox_retention" {
  storage_account_id = azurerm_storage_account.this.id

  rule {
    name    = "delete-sandbox-photos-after-1-day"
    enabled = true

    filters {
      prefix_match = ["sandbox/"]
      blob_types   = ["blockBlob"]
    }

    actions {
      base_blob {
        delete_after_days_since_creation_greater_than = 1
      }
    }
  }
}
