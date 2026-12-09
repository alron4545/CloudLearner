variable "subscription_id" {
  description = "Your Azure subscription ID (az account show --query id -o tsv)."
  type        = string
}

variable "location" {
  description = "Azure region. Azure for Students subscriptions only allow some regions; change this if you get a 'RequestDisallowedByAzure' policy error."
  type        = string
  default     = "westus2"
}

variable "project" {
  description = "Short project name used in resource names (lowercase letters and numbers only)."
  type        = string
  default     = "vault"

  validation {
    condition     = can(regex("^[a-z0-9]{3,8}$", var.project))
    error_message = "project must be 3-8 lowercase letters or numbers."
  }
}

variable "environment" {
  description = "Environment name, e.g. dev or prod."
  type        = string
  default     = "dev"

  validation {
    condition     = can(regex("^[a-z0-9]{2,5}$", var.environment))
    error_message = "environment must be 2-5 lowercase letters or numbers."
  }
}

variable "github_repo" {
  description = "GitHub repository allowed to deploy, as owner/name (e.g. jsmith/the-vault)."
  type        = string

  validation {
    condition     = can(regex("^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", var.github_repo))
    error_message = "github_repo must look like owner/name."
  }
}

variable "github_branch" {
  description = "Only workflows running on this branch can deploy."
  type        = string
  default     = "main"
}

variable "github_oidc_subject" {
  description = "Exact OIDC subject GitHub sends, if it uses the newer ID-based format (copy it from an AADSTS700213 error, e.g. repo:owner@123/name@456:ref:refs/heads/main). Leave empty to use repo:<github_repo>:ref:refs/heads/<github_branch>."
  type        = string
  default     = ""
}

variable "alert_email" {
  description = "Email for error alerts and budget alerts. Leave empty to skip creating alerts."
  type        = string
  default     = ""
}

variable "monthly_budget" {
  description = "Monthly budget in USD for the resource group. You get emailed at 80% and 100%."
  type        = number
  default     = 20
}

variable "min_replicas" {
  description = "Minimum app copies. 0 = scale to zero when nobody's visiting (cheapest, but the first visit is slower)."
  type        = number
  default     = 0
}

variable "max_replicas" {
  description = "Maximum app copies autoscaling can add."
  type        = number
  default     = 3
}

variable "bootstrap_image" {
  description = "Placeholder image for the very first deploy, before CI has pushed the real one. Listens on port 8080 like the real app."
  type        = string
  default     = "mcr.microsoft.com/dotnet/samples:aspnetapp"
}

variable "grant_current_user_table_access" {
  description = "Let the person running Terraform read/write the progress table (for local development and the Storage Browser in the portal)."
  type        = bool
  default     = true
}
