# Private registry that stores the app's container images.
# admin_enabled = false: no shared admin username/password; everything signs in with an identity.
resource "azurerm_container_registry" "this" {
  name                = "acr${local.compact}"
  resource_group_name = azurerm_resource_group.this.name
  location            = azurerm_resource_group.this.location
  sku                 = "Basic"
  admin_enabled       = false
  tags                = local.tags
}
