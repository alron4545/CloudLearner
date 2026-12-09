# ---------------------------------------------------------------------------
# Logs, monitoring, alerts and a budget
# ---------------------------------------------------------------------------

# All container logs (stdout) land here and can be searched with KQL.
resource "azurerm_log_analytics_workspace" "this" {
  name                = "log-${local.name}"
  location            = azurerm_resource_group.this.location
  resource_group_name = azurerm_resource_group.this.name
  sku                 = "PerGB2018"
  retention_in_days   = 30
  daily_quota_gb      = 0.5 # cost guardrail for a student subscription
  tags                = local.tags
}

# Request rates, response times, failures and exceptions from the app itself.
resource "azurerm_application_insights" "this" {
  name                = "appi-${local.name}"
  location            = azurerm_resource_group.this.location
  resource_group_name = azurerm_resource_group.this.name
  workspace_id        = azurerm_log_analytics_workspace.this.id
  application_type    = "web"
  tags                = local.tags
}

resource "azurerm_monitor_action_group" "owner" {
  count               = var.alert_email == "" ? 0 : 1
  name                = "ag-${local.name}-owner"
  resource_group_name = azurerm_resource_group.this.name
  short_name          = "vaultowner"
  tags                = local.tags

  email_receiver {
    name                    = "owner"
    email_address           = var.alert_email
    use_common_alert_schema = true
  }
}

# Email the owner if the app starts throwing server errors.
resource "azurerm_monitor_metric_alert" "server_errors" {
  count               = var.alert_email == "" ? 0 : 1
  name                = "alert-${local.name}-5xx"
  resource_group_name = azurerm_resource_group.this.name
  scopes              = [azurerm_container_app.this.id]
  description         = "More than 5 server errors (HTTP 5xx) in 5 minutes."
  severity            = 2
  frequency           = "PT5M"
  window_size         = "PT5M"
  tags                = local.tags

  criteria {
    metric_namespace = "Microsoft.App/containerApps"
    metric_name      = "Requests"
    aggregation      = "Total"
    operator         = "GreaterThan"
    threshold        = 5

    dimension {
      name     = "statusCodeCategory"
      operator = "Include"
      values   = ["5xx"]
    }
  }

  action {
    action_group_id = azurerm_monitor_action_group.owner[0].id
  }
}

# Mission 5 in real life: a budget alert so a mistake can't become a $2,340 bill.
resource "azurerm_consumption_budget_resource_group" "this" {
  count             = var.alert_email == "" ? 0 : 1
  name              = "budget-${local.name}"
  resource_group_id = azurerm_resource_group.this.id
  amount            = var.monthly_budget
  time_grain        = "Monthly"

  time_period {
    start_date = formatdate("YYYY-MM-01'T'00:00:00Z", timestamp())
  }

  notification {
    enabled        = true
    threshold      = 80
    operator       = "GreaterThanOrEqualTo"
    threshold_type = "Actual"
    contact_emails = [var.alert_email]
  }

  notification {
    enabled        = true
    threshold      = 100
    operator       = "GreaterThanOrEqualTo"
    threshold_type = "Forecasted"
    contact_emails = [var.alert_email]
  }

  lifecycle {
    # The start date is set once; don't change it on every apply.
    ignore_changes = [time_period]
  }
}
