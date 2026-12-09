resource "random_password" "flask_secret" {
  length  = 48
  special = false
}

# Password for the teacher analytics dashboard. Read it with:
#   terraform output -raw admin_password
resource "random_password" "admin" {
  length  = 24
  special = false
}

resource "azurerm_container_app_environment" "this" {
  name                       = "cae-${local.name}"
  location                   = azurerm_resource_group.this.location
  resource_group_name        = azurerm_resource_group.this.name
  log_analytics_workspace_id = azurerm_log_analytics_workspace.this.id
  tags                       = local.tags
}

resource "azurerm_container_app" "this" {
  name                         = "ca-${local.name}"
  container_app_environment_id = azurerm_container_app_environment.this.id
  resource_group_name          = azurerm_resource_group.this.name
  revision_mode                = "Single"
  tags                         = local.tags

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.app.id]
  }

  # Pull images from our private registry using the app's identity (no password).
  registry {
    server   = azurerm_container_registry.this.login_server
    identity = azurerm_user_assigned_identity.app.id
  }

  # Secrets are stored encrypted by Container Apps and handed to the app as
  # environment variables. They never appear in the code or in GitHub.
  secret {
    name  = "flask-secret-key"
    value = random_password.flask_secret.result
  }

  secret {
    name  = "appinsights-connection-string"
    value = azurerm_application_insights.this.connection_string
  }

  secret {
    name  = "admin-password"
    value = random_password.admin.result
  }

  ingress {
    external_enabled           = true
    target_port                = 8080
    transport                  = "auto"
    allow_insecure_connections = false # HTTPS only

    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }

  template {
    min_replicas = var.min_replicas
    max_replicas = var.max_replicas

    # Mission 2 in real life: add a copy of the app for every 20 requests in flight.
    http_scale_rule {
      name                = "http-concurrency"
      concurrent_requests = "20"
    }

    container {
      name   = "vault"
      image  = var.bootstrap_image
      cpu    = 0.25
      memory = "0.5Gi"

      env {
        name  = "APP_ENV"
        value = "production"
      }
      env {
        name  = "PORT"
        value = "8080"
      }
      env {
        name  = "STORAGE_TABLE_ENDPOINT"
        value = azurerm_storage_account.this.primary_table_endpoint
      }
      env {
        name  = "STORAGE_BLOB_ENDPOINT"
        value = azurerm_storage_account.this.primary_blob_endpoint
      }
      env {
        name  = "SANDBOX_CONTAINER"
        value = azurerm_storage_container.sandbox.name
      }
      env {
        name        = "ADMIN_PASSWORD"
        secret_name = "admin-password"
      }
      env {
        # Tells the Azure SDK which managed identity to use.
        name  = "AZURE_CLIENT_ID"
        value = azurerm_user_assigned_identity.app.client_id
      }
      env {
        name        = "FLASK_SECRET_KEY"
        secret_name = "flask-secret-key"
      }
      env {
        name        = "APPLICATIONINSIGHTS_CONNECTION_STRING"
        secret_name = "appinsights-connection-string"
      }

      liveness_probe {
        transport = "TCP"
        port      = 8080
      }

      readiness_probe {
        transport = "TCP"
        port      = 8080
      }
    }
  }

  lifecycle {
    # After the first deploy, GitHub Actions owns the image tag. Don't let a
    # later `terraform apply` roll the app back to the placeholder image.
    ignore_changes = [template[0].container[0].image]
  }

  depends_on = [
    azurerm_role_assignment.app_acr_pull,
    azurerm_role_assignment.app_tables,
    azurerm_role_assignment.app_sandbox_blobs,
  ]
}
