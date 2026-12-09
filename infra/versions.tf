terraform {
  required_version = ">= 1.6.0"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.14"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }

  # State is kept locally (terraform.tfstate, which is git-ignored because it
  # contains secrets). For a team, move it to an Azure Storage backend:
  # https://learn.microsoft.com/azure/developer/terraform/store-state-in-azure-storage
}

provider "azurerm" {
  features {}

  subscription_id = var.subscription_id

  # Talk to storage with Entra ID (Azure AD) instead of storage account keys,
  # because the storage account has key-based access turned off.
  storage_use_azuread = true

  # New subscriptions (including Azure for Students) often haven't enabled
  # Container Apps yet. This registers it automatically on first apply.
  resource_providers_to_register = ["Microsoft.App"]
}
