data "azurerm_client_config" "current" {}

resource "random_string" "suffix" {
  length  = 5
  special = false
  upper   = false
}

locals {
  # Some Azure names (registry, storage) must be globally unique and letters/numbers only,
  # so they use the compact form with a random suffix.
  name    = "${var.project}-${var.environment}"
  compact = "${var.project}${var.environment}${random_string.suffix.result}"

  tags = {
    project     = var.project
    environment = var.environment
    managed_by  = "terraform"
    purpose     = "cloud-computing-final-project"
  }
}

resource "azurerm_resource_group" "this" {
  name     = "rg-${local.name}"
  location = var.location
  tags     = local.tags
}
