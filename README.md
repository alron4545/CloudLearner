# The Vault ☁️🔐
### A story game that teaches high schoolers cloud computing, hosted on Microsoft Azure

![CI/CD](https://github.com/alron4545/CloudLearner/actions/workflows/pipeline.yml/badge.svg)

**The Vault** is a six-mission web game. The player is the tech-savvy friend of Sam, a high schooler running a secret homework-sharing website. As The Vault grows, it hits real cloud problems: it crashes during finals week, uploads go missing, a helper leaks every file, a forgotten test racks up a $2,340 bill, and the school's IT admin shows that "deleted" doesn't mean gone. Each problem teaches one cloud concept, followed by a short quiz with feedback on every answer.

The **Jargon Buster** is built into every page. Cloud terms that sound scary (*virtual machine*, *load balancer*, *managed identity*…) are highlighted like a highlighter pen. Tapping a term opens a card that rates how scary it *sounds*, explains it in one plain sentence, and gives an everyday analogy ("Think of it like a substitute teacher getting one classroom key, not the master key").

The app runs on the same ideas it teaches: autoscaling, storage kept separate from the servers, least-privilege identities with no passwords, logs, and a budget alert. The in-app **Behind the scenes** page points this out to students.

> The Vault is fictional. The story ends with the scheme falling apart, and the player picks how Sam makes it right.

**Beyond the story:**
- **Sandbox:** students upload a real photo to **Azure Blob Storage** and get a step-by-step trace, built from the real values of that upload, showing how it was stored and retrieved.
- **Behind the scenes:** shows how the **CI/CD pipeline** ships every change, with links to the exact commit and pipeline run behind the version that's live.
- **Teacher analytics dashboard:** behind a login, shows completion, the hardest questions and which jargon students look up most.

## Assignment requirements checklist

| Technical expectation | How this project meets it | Evidence |
|---|---|---|
| **Cloud provider** | Microsoft Azure: Container Apps, Blob + Table Storage, Container Registry, Log Analytics, Application Insights, Monitor, Cost Management | [§2](#2-cloud-provider-and-services), `infra/` |
| **Infrastructure as Code** | *All* infrastructure (about 30 resources) is provisioned by Terraform. Nothing is created by hand in the portal | [§7](#7-deploy-to-azure-with-terraform), `infra/*.tf` |
| **Identity management** | Two **user-assigned managed identities** (app and CI). GitHub signs in with **OIDC federated credentials**, so no client secret exists | [§8](#8-identity-management-and-permissions), `infra/identity.tf` |
| **Permissions** | Every role is scoped to a single resource, down to **one blob container**. A **custom role** replaces Contributor for CI. Owner/admin is never used | [§8](#8-identity-management-and-permissions) |
| **Testing** | 131 automated tests (unit, content validation, security, access control, image cleaning) and a **post-deploy smoke test** that uploads a photo to the live Blob Storage, downloads it and deletes it | [§9](#9-testing), `tests/` |
| **CI/CD** | GitHub Actions: lint → test → Terraform validate → secret scan → build → container boot test → vulnerability scan → OIDC deploy → live smoke test | [§10](#10-cicd-pipeline), `.github/workflows/pipeline.yml` |
| **Security** | Storage keys disabled, private blob container, secrets only in Container Apps secrets, CSRF, strict CSP, PIN hashing, login lockouts, EXIF/GPS stripping, non-root container, Trivy and gitleaks | [§11](#11-security-practices) |
| **Documentation** | This README: architecture diagram, setup, deployment, identity, tests, pipeline, troubleshooting, screenshots | here + `docs/` |
| **Observability** (expected for apps) | Health/readiness endpoints, JSON logs in Log Analytics, Application Insights, 5xx alert, budget alert, analytics dashboard | [§12](#12-monitoring-and-logging), `docs/observability.md` |

---

## Contents
1. [The problem](#1-the-problem)
2. [Cloud provider and services](#2-cloud-provider-and-services)
3. [Architecture](#3-architecture)
4. [Repository layout](#4-repository-layout)
5. [Prerequisites](#5-prerequisites)
6. [Run it locally](#6-run-it-locally)
7. [Deploy to Azure with Terraform](#7-deploy-to-azure-with-terraform)
8. [Identity management and permissions](#8-identity-management-and-permissions)
9. [Testing](#9-testing)
10. [CI/CD pipeline](#10-cicd-pipeline)
11. [Security practices](#11-security-practices)
12. [Monitoring and logging](#12-monitoring-and-logging)
13. [Cost and cleanup](#13-cost-and-cleanup)
13a. [Sandbox and analytics dashboard](#13a-sandbox-and-analytics-dashboard)
14. [Screenshots](#14-screenshots)
15. [Editing the lessons](#15-editing-the-lessons)

---

## 1. The problem

High schoolers use the cloud every day (streaming, school apps, games) but rarely learn how it works. Beginner material is full of jargon like *infrastructure*, *authorization* and *blob storage*, and that vocabulary makes the topic feel harder than it is.

The Vault addresses this in three ways:

- **A story instead of a lecture.** Every concept appears as a problem the player needs to solve (the site crashed, so what now?).
- **Jargon explained where students run into it.** Students don't have to leave the page to look up a word. They tap it and get the explanation right there.
- **Lessons with real stakes.** Security, cost and digital-footprint lessons hit harder when students see the consequences play out.

## 2. Cloud provider and services

**Microsoft Azure**

| Service | What it does here |
|---|---|
| **Azure Container Apps** | Runs the containerized Flask app. Handles HTTPS, load balancing and autoscaling from 0 to 3 copies |
| **Azure Container Registry** (Basic) | Private storage for the app's Docker images |
| **Azure Storage: Table Storage** | Player progress, sandbox accounts (hashed PINs), photo metadata, and anonymous analytics events |
| **Azure Storage: Blob Storage** | Sandbox photos, in a **private** container with a lifecycle rule that deletes them after 1 day |
| **User-assigned managed identities** | One identity for the app, one for GitHub Actions. No passwords anywhere |
| **Microsoft Entra ID federated credentials** | Let GitHub Actions sign in with OIDC instead of a stored secret |
| **Azure RBAC + a custom role** | Least-privilege permissions for each identity |
| **Log Analytics** | Collects container logs, searchable with KQL |
| **Application Insights** | Request, error and dependency telemetry from the app |
| **Azure Monitor alerts + Cost Management budget** | Emails the owner on server errors and when spending gets close to the limit |

**Tools:** Terraform (azurerm 4.x), GitHub Actions, Docker, Python 3.12 / Flask / gunicorn, pytest, ruff, Trivy, gitleaks.

## 3. Architecture

![Architecture diagram](docs/architecture.png)

<details><summary>Same diagram as editable Mermaid (GitHub renders this)</summary>

```mermaid
flowchart LR
  student(["Student's browser"]) -- HTTPS --> ingress
  gh(["GitHub Actions"]) -- "OIDC token" --> idgh
  subgraph azure["Azure · rg-vault-dev"]
    subgraph cae["Container Apps environment"]
      ingress["Ingress: HTTPS + load balancer"] --> app["Container App (Flask)<br/>autoscale 0–3"]
    end
    idapp{{"id-vault-dev-app"}}
    idgh{{"id-vault-dev-github"}}
    acr[("Container Registry")]
    st[("Table Storage")]
    law["Log Analytics"]
    appi["Application Insights"]
  end
  app -.-> idapp
  idapp -- AcrPull --> acr
  idapp -- Table Data Contributor --> st
  idgh -- AcrPush --> acr
  idgh -- "Vault Deployer (custom)" --> app
  app --> law
  app --> appi
```
</details>

**How a request flows**

1. A student opens the app's `https://…azurecontainerapps.io` address. The Container Apps **ingress** terminates HTTPS and load-balances across however many copies are running.
2. The **HTTP scale rule** adds a copy for every 20 requests in flight (up to 3) and scales to **zero** when nobody is playing. This is Mission 2 and Mission 5 in practice.
3. The Flask app renders the story, highlights jargon, and grades answers on the server.
4. Progress is saved in **Table Storage**. The app signs in with its **managed identity** (`AZURE_CLIENT_ID` tells the Azure SDK which one), so there is no connection string or storage key. The storage account has key access **disabled**.
5. Every request writes a JSON log line to stdout, which goes to **Log Analytics**. **Application Insights** records requests, exceptions and Table Storage calls.

**How a change gets deployed**

1. A push to `main` runs the pipeline: tests, Terraform validation, a secret scan, and an image build plus vulnerability scan.
2. The deploy job signs in to Azure as `id-vault-dev-github` using **OIDC** (GitHub's short-lived token is exchanged through the federated credential), pushes the image to ACR, and runs `az containerapp update`.
3. A **smoke test** checks the live URL and waits until `/healthz` reports the new commit SHA.

**Who creates what:** Terraform is applied **once by you** from your laptop (you own the subscription). It creates every resource and identity. The pipeline then only *updates the app*. It has no permission to create, delete or change any other infrastructure. See [§8](#8-identity-management-and-permissions) for why.

## 4. Repository layout

```
the-vault/
├── app/                        # the web application
│   ├── vault/
│   │   ├── content/
│   │   │   ├── missions.yaml   # the 6-mission story, questions, feedback
│   │   │   └── glossary.yaml   # 44 Jargon Buster terms
│   │   ├── templates/          # Jinja2 HTML
│   │   ├── static/             # CSS, scaling simulator JS, favicon
│   │   ├── __init__.py         # app factory, logging, App Insights, security headers
│   │   ├── routes.py           # pages, game logic, /healthz, /readyz
│   │   ├── jargon.py           # the Jargon Buster highlighter
│   │   ├── store.py            # progress storage (Azure Table / in-memory)
│   │   ├── sandbox.py          # photo upload sandbox + storage/retrieval trace
│   │   ├── sandbox_store.py    # Blob Storage + Table metadata (Azure / in-memory)
│   │   ├── images.py           # image validation, EXIF/GPS stripping, resizing, hashing
│   │   ├── admin.py            # teacher login + analytics dashboard
│   │   ├── events.py           # anonymous analytics events (Azure Table)
│   │   ├── security.py         # CSRF protection + HTTP security headers
│   │   └── logging_setup.py    # JSON logs
│   ├── Dockerfile              # non-root, slim Python image
│   ├── gunicorn.conf.py
│   └── requirements*.txt       # pinned dependencies
├── infra/                      # Terraform
│   ├── versions.tf  variables.tf  main.tf  outputs.tf
│   ├── containerapp.tf         # Container Apps environment + app + secrets + scaling
│   ├── identity.tf             # managed identities, OIDC federation, RBAC, custom role
│   ├── storage.tf  registry.tf  monitoring.tf
│   └── terraform.tfvars.example
├── tests/                      # pytest suite + post-deploy smoke test
├── .github/workflows/pipeline.yml
├── scripts/                    # run-local, connect-github, cleanup
└── docs/                       # architecture diagram, observability guide, screenshots
```

## 5. Prerequisites

| Tool | Version | Install |
|---|---|---|
| Azure subscription | Azure for Students works | <https://azure.microsoft.com/free/students> |
| Azure CLI | 2.60+ | <https://learn.microsoft.com/cli/azure/install-azure-cli> |
| Terraform | 1.6+ | <https://developer.hashicorp.com/terraform/install> |
| Python | 3.12 | <https://www.python.org/downloads/> |
| Git + a GitHub account | | <https://git-scm.com> |
| GitHub CLI (optional) | | <https://cli.github.com>, used by `scripts/connect-github.sh` |
| Docker (optional) | | Only needed to build the image on your own machine. CI builds it for you |

You need **Owner** (or Contributor + User Access Administrator) on the subscription, because Terraform creates role assignments and a custom role. Azure for Students accounts are Owner of their own subscription by default.

## 6. Run it locally

```bash
./scripts/run-local.sh          # http://localhost:8080
```

or manually:

```bash
cd app
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
FLASK_SECRET_KEY=local-dev WEB_CONCURRENCY=1 gunicorn --config gunicorn.conf.py wsgi:app
```

Without `STORAGE_TABLE_ENDPOINT` set, progress is kept in memory, so run a single worker (`WEB_CONCURRENCY=1`). Two processes would each have their own memory, which is exactly the "files saved on one server" problem from Mission 3. To use the real Azure table locally after deploying, run `az login`, then:

```bash
export STORAGE_TABLE_ENDPOINT=$(terraform -chdir=../infra output -raw storage_table_endpoint)
```

Terraform gives *you* Table Data Contributor for this (`grant_current_user_table_access = true`).

## 7. Deploy to Azure with Terraform

### 7.1 Sign in and pick your subscription

```bash
az login
az account show --query "{name:name, id:id}" -o table
```

Make sure the subscription has the Azure services this project uses turned on ("registered"). Terraform also registers Container Apps automatically, but running this once avoids a `MissingSubscriptionRegistration` error:

```bash
for ns in Microsoft.App Microsoft.OperationalInsights Microsoft.ContainerRegistry Microsoft.Insights Microsoft.Storage Microsoft.ManagedIdentity; do
  az provider register --namespace $ns
done
az provider show --namespace Microsoft.App --query registrationState -o tsv   # wait until it says Registered
```

### 7.2 Configure

```bash
cd infra
cp terraform.tfvars.example terraform.tfvars
```

Edit `terraform.tfvars`:

```hcl
subscription_id = "<your subscription id>"
github_repo     = "<your-github-username>/the-vault"   # exact, case-sensitive
location        = "westus2"
alert_email     = "you@school.edu"                      # "" to skip alerts and budget
monthly_budget  = 20
```

> **Azure for Students region policy:** if `apply` fails with `RequestDisallowedByAzure`, your subscription only allows certain regions. Check the allowed list in Portal → Policy → Assignments, then change `location`.

### 7.3 Plan and apply

```bash
terraform init
terraform fmt          # tidy formatting (CI checks this)
terraform validate
terraform plan -out tfplan
terraform apply tfplan
```

This takes about 5–8 minutes and creates about 20 resources. On this first run, the container app uses a **placeholder image** (`mcr.microsoft.com/dotnet/samples:aspnetapp`, which also listens on port 8080) because the registry is still empty. The first pipeline run replaces it with The Vault. `lifecycle.ignore_changes` stops later `terraform apply` runs from rolling the image back.

Useful outputs:

```bash
terraform output app_url
terraform output github_secrets
terraform output github_variables
```

### 7.4 Connect GitHub to Azure

Either run the helper script (needs `gh auth login`):

```bash
./scripts/connect-github.sh <your-github-username>/the-vault
```

or add the values by hand under **GitHub → Settings → Secrets and variables → Actions**:

| Type | Name | Value from |
|---|---|---|
| Secret | `AZURE_CLIENT_ID` | `terraform output github_secrets` |
| Secret | `AZURE_TENANT_ID` | 〃 |
| Secret | `AZURE_SUBSCRIPTION_ID` | 〃 |
| Variable | `ACR_NAME` | `terraform output github_variables` |
| Variable | `CONTAINER_APP_NAME` | 〃 |
| Variable | `RESOURCE_GROUP` | 〃 |

These are **IDs, not passwords**. Knowing them doesn't let anyone sign in, because only a workflow from your repo's `main` branch can get a token. They're stored as secrets anyway so they stay hidden in logs.

### 7.5 Deploy

Push to `main` (or open **Actions → CI/CD → Run workflow**). When the run turns green, open `terraform output app_url`.

## 8. Identity management and permissions

There are **two non-human identities**, each with only the access its job needs:

| Identity | Used by | Role | Scope | Why |
|---|---|---|---|---|
| `id-vault-dev-app` | The running app | `AcrPull` | Container registry | Download its own image |
| | | `Storage Table Data Contributor` | Storage account | Read/write progress, sandbox metadata, analytics events. **No** management access |
| | | `Storage Blob Data Contributor` | **The `sandbox` container only** | Upload, read and delete sandbox photos. Can't touch any other container |
| `id-vault-dev-github` | GitHub Actions | `AcrPush` | Container registry | Upload new images |
| | | **`Vault Deployer`** (custom) | Resource group | Update the container app's image, **nothing else** |
| *You* (optional) | Local dev | `Storage Table Data Contributor` + `Storage Blob Data Contributor` (sandbox container) | Storage account / container | Run locally against real storage / browse it in the portal's Storage browser |

There are also **two human-facing logins inside the app**, neither of which touches Azure credentials:

| Login | Protects | How it's secured |
|---|---|---|
| Sandbox username + 4-digit PIN | A student's own photos | PIN stored as a salted **hash** (werkzeug PBKDF2/scrypt), 5 wrong PINs → 15-minute lockout, photos served only to their owner (others get 404) |
| Teacher dashboard (`admin`) | Analytics | Password **generated by Terraform**, stored as a Container Apps secret, compared in constant time, 5 failures per IP → 15-minute lockout, sessions expire after 2 hours, no open redirects |

**The custom `Vault Deployer` role** (`infra/identity.tf`) allows only:

```
Microsoft.Resources/subscriptions/resourceGroups/read
Microsoft.ContainerRegistry/registries/read
Microsoft.App/containerApps/read | write | listSecrets/action | */read
Microsoft.App/managedEnvironments/read | join/action
Microsoft.App/locations/*/read
Microsoft.ManagedIdentity/userAssignedIdentities/read | assign/action
```

The built-in **Contributor** role would let a compromised pipeline delete the storage account, open the registry to the public, or create expensive VMs. `Vault Deployer` can't do any of that, and it only applies inside this one resource group.

**No Owner or admin rights for any identity.** The registry's admin user is disabled, storage account keys are disabled, and nothing in the repo holds a password.

**Why the pipeline doesn't run `terraform apply`:** creating role assignments needs Owner-level rights. Giving those to CI would turn the pipeline into the most powerful thing in the subscription. Instead, the person who owns the subscription applies infrastructure changes, and the pipeline only ships code. The pipeline still checks every Terraform change with `fmt` and `validate`. Extension idea: run `terraform plan` in CI with a read-only identity and a remote state backend.

**How OIDC sign-in works:** `azurerm_federated_identity_credential` tells Azure to trust tokens from `https://token.actions.githubusercontent.com` whose subject is exactly `repo:<you>/the-vault:ref:refs/heads/main`. A fork, another branch or another repo gets rejected.

Verify the assignments:

```bash
az role assignment list --all -o table \
  --query "[?contains(scope, 'rg-vault-dev')].{who:principalName, role:roleDefinitionName, scope:scope}"
```

## 9. Testing

```bash
pip install -r app/requirements-dev.txt
pytest --cov            # 131 tests, ~4 seconds, no Azure needed
ruff check . && ruff format --check .
```

| Test file | What it proves |
|---|---|
| `tests/test_jargon.py` | Highlighter picks the longest match ("virtual machine", not "machine"), highlights only the first mention per page, ignores partial words ("serverless"), is case-insensitive, and **escapes HTML** so content can't inject scripts |
| `tests/test_content.py` | **Content validation:** every question has exactly one correct answer, every option has feedback, every mission introduces at least 3 terms, every glossary explanation is **25 words or less**, badges and ids are unique |
| `tests/test_app.py` | Full playthrough to the certificate, mission locking, wrong answers don't save progress, CSRF rejection, nickname validation (XSS/SQL-style input rejected), security headers, HttpOnly cookies, `/healthz`, and `/readyz` returning 503 when storage is down |
| `tests/test_store.py` | Progress round-trips through the Azure Table entity format, using a fake table client so no cloud account is needed |
| `tests/test_sandbox.py` | **GPS and camera metadata are stripped**, renamed programs and SVGs are rejected as non-images, PINs are stored hashed, **PIN guessing locks out**, blob names never contain the username, **other users can't see your photo** (403/404), duplicates are detected by hash, delete removes both blob and row |
| `tests/test_admin.py` | Dashboard requires login, wrong passwords are refused, **brute force is locked out**, no open redirect after login, numbers match real gameplay, hardest questions rank correctly, **events never contain nicknames** |
| `tests/smoke_test.py` | **Runs against the live Azure URL after every deploy:** health, readiness (proves the managed identity can reach Table Storage), HTTPS, security headers, the jargon highlighter, the **new version** is serving traffic, the dashboard demands a login, and a full **sandbox round trip**: upload a photo to Blob Storage, download it, confirm a stranger can't, then delete it |

The pipeline also starts the built container and checks `/healthz` before pushing it anywhere.

Run the smoke test by hand:

```bash
BASE_URL=$(terraform -chdir=infra output -raw app_url) python tests/smoke_test.py
```

## 10. CI/CD pipeline

`.github/workflows/pipeline.yml` runs on every push and pull request:

```
           ┌─────────────┐
 push/PR ─►│ Lint & test │──┐
           └─────────────┘  │  ┌──────────────────────┐
           ┌─────────────┐  ├─►│ Build & scan image   │──┐
           │ Terraform   │  │  │ docker build, run,   │  │
           │ fmt/validate│  │  │ /healthz, Trivy      │  │   main only
           └─────────────┘  │  └──────────────────────┘  │  ┌───────────────────────────┐
           ┌─────────────┐  │                            ├─►│ Deploy to Azure (OIDC)    │
           │ Secret scan │──┴────────────────────────────┘  │ push → update → smoke test│
           │ (gitleaks)  │                                  └───────────────────────────┘
           └─────────────┘
```

| Job | Does | Fails the build when |
|---|---|---|
| **Lint & test** | ruff + pytest with coverage; uploads JUnit and coverage reports as artifacts | Any lint error or failing test |
| **Terraform** | `fmt -check`, `init -backend=false`, `validate` | Badly formatted or invalid Terraform |
| **Secret scan** | gitleaks over the **entire git history** | Something that looks like a key or password was committed |
| **Build & scan** | Builds the image, runs it, checks `/healthz`, Trivy vulnerability scan | Container won't start, or a fixable **CRITICAL** CVE (HIGH ones are reported) |
| **Deploy** | OIDC login → push image tagged with the commit SHA → `az containerapp update` → smoke test | Any step fails, or the live app isn't serving the new version |

Deploy only runs on `main`, only after **all four** checks pass, and only once the `ACR_NAME` variable exists (so the pipeline stays green before Azure is set up). Pull requests get every check but never deploy. Images are tagged with the commit SHA, so every running version traces back to a commit. To roll back, re-run an older workflow run.

## 11. Security practices

| Practice | Where |
|---|---|
| **No stored credentials.** OIDC for CI, managed identities for the app | `identity.tf`, `pipeline.yml`, `store.py` |
| **Storage account keys disabled**, no public blob access, TLS 1.2+, HTTPS only | `storage.tf` |
| **Registry admin user disabled** | `registry.tf` |
| **Least privilege:** scoped roles plus a custom role instead of Contributor | `identity.tf` |
| **App secrets** (Flask session key, App Insights connection string) generated by Terraform and stored as Container Apps secrets, never in git | `containerapp.tf` |
| **State and tfvars git-ignored** (Terraform state contains secrets) | `.gitignore` |
| **Secret scanning** of the full history on every push | `pipeline.yml` (gitleaks) |
| **Image vulnerability scanning** with a CRITICAL gate | `pipeline.yml` (Trivy) |
| **Non-root container**, slim base image, OS packages upgraded at build | `Dockerfile` |
| **Pinned dependencies and action versions** | `requirements.txt`, `pipeline.yml` |
| **CSRF tokens** on every form, **strict Content-Security-Policy** (no inline scripts), `X-Content-Type-Options`, `frame-ancestors 'none'`, HSTS | `security.py` |
| **HttpOnly + SameSite + Secure** session cookie | `__init__.py` |
| **All content HTML-escaped** before jargon highlighting | `jargon.py` (+ test) |
| **Input validation:** nickname/username whitelist regexes, 9 MB request limit, uploads decoded and re-encoded by Pillow (rejects non-images and decompression bombs) | `routes.py`, `sandbox.py`, `images.py` |
| **Photo privacy:** EXIF metadata incl. **GPS location stripped**, private container, served only to the owner with `Cache-Control: private`, auto-deleted after 24 h | `images.py`, `sandbox.py`, `storage.tf` |
| **Hashed PINs + login lockouts** for the sandbox and the dashboard | `sandbox.py`, `admin.py`, `security.py` |
| **Privacy for minors:** nicknames only, the UI tells students not to use their real name, nicknames never logged | `routes.py`, `index.html` |
| **HTTPS-only ingress** | `containerapp.tf` |

Recommended GitHub settings: turn on **Secret scanning + push protection** and **Dependabot alerts** (Settings → Code security), and require the CI/CD checks to pass before merging into `main`.

## 12. Monitoring and logging

Because this is a running web app, it has:

- **`/healthz`** (liveness) and **`/readyz`** (readiness: proves the managed identity can reach Table Storage)
- **Structured JSON logs** for every request and game event, going to Log Analytics
- **Application Insights** for request rates, response times, failures and exceptions with stack traces
- **An email alert** when there are more than 5 HTTP 5xx errors in 5 minutes
- **A budget alert** at 80% actual / 100% forecast of the monthly budget

Example (Log Analytics → Logs): which missions are hardest?

```kusto
ContainerAppConsoleLogs_CL
| extend log = parse_json(Log_s)
| where log.message == "mission_submitted"
| summarize attempts = count(), passes = countif(tobool(log.passed)) by mission = toint(log.mission)
| extend pass_rate = round(100.0 * passes / attempts, 1)
```

More queries, the live log stream command, and a **troubleshooting table** (permission propagation, image pull failures, OIDC subject mismatch, cold starts) are in **[docs/observability.md](docs/observability.md)**.

## 13. Cost and cleanup

Designed to fit comfortably inside Azure for Students credit:

- **Container Apps** scale to zero, and the monthly free grant covers light classroom use
- **Container Registry Basic** is the main fixed cost, roughly $5/month
- **Log Analytics** has a 0.5 GB/day cap and 30-day retention
- **Table and Blob Storage** cost pennies (photos auto-delete after a day)

Check current prices with the [Azure pricing calculator](https://azure.microsoft.com/pricing/calculator/). When you're done, delete everything (Mission 5's lesson):

```bash
./scripts/cleanup.sh     # runs terraform destroy after you confirm
```

## 13a. Sandbox and analytics dashboard

### Sandbox (`/sandbox`)

1. A student picks a username and 4-digit PIN. The same pair later brings back their photos from any device.
2. They upload a photo (JPEG/PNG/GIF/WebP, up to 8 MB).
3. The app **decodes** it to prove it's an image, **strips EXIF** (camera model, time, **GPS**), resizes it to at most 1600 px, re-saves it as JPEG and computes a **SHA-256** hash.
4. It uploads the blob to the private `sandbox` container as `<fingerprint-of-username>/<id>.jpg` using its **managed identity**, then writes a metadata row to the `uploads` table.
5. The **trace page** shows every step with real values from that upload: bytes, removed fields, hash, blob name, ETag, timings. It then fetches the blob again live to show the retrieval path. A "try opening the blob directly" link proves the container is private: Azure refuses with `PublicAccessNotPermitted`.

Data model:

| Store | Name | Key | Holds |
|---|---|---|---|
| Blob container | `sandbox` | `<userkey>/<uploadid>.jpg` | Cleaned photo bytes (+ `sha256` blob metadata) |
| Table | `sandboxusers` | `user` / userkey | Display name, PIN hash |
| Table | `uploads` | userkey / newest-first row key | Blob name, size, hash, trace JSON |

### Teacher dashboard (`/admin`)

Sign in with username `admin` and the password from:

```bash
terraform -chdir=infra output -raw admin_password
```

It shows players, completion rate, active players per day, pass rate per mission, the **five hardest questions**, the **most-tapped jargon words**, the endings students chose, and sandbox usage, for the last 7 or 30 days. The data comes from the `events` table. Events hold a random player ID and what happened, **never nicknames, usernames or photos**. CI smoke-test uploads are excluded.

## 14. Screenshots

> 📸 Replace the placeholders below with screenshots from **your own** deployment. A checklist of what to capture is in [docs/screenshots/README.md](docs/screenshots/README.md).

**The app** (captured from a local run):

| Home | Jargon Buster popover |
|---|---|
| ![Home](docs/screenshots/app/01-home.png) | ![Jargon popover](docs/screenshots/app/03-jargon-popover.png) |

| Mission 2 autoscaling simulator | Quiz feedback |
|---|---|
| ![Simulator](docs/screenshots/app/09-sim-auto.png) | ![Results](docs/screenshots/app/05-result-wrong.png) |

| Mission map | Jargon Buster glossary |
|---|---|
| ![Map](docs/screenshots/app/02-map.png) | ![Glossary](docs/screenshots/app/10-glossary.png) |

| Sandbox: storage and retrieval trace | Teacher analytics dashboard |
|---|---|
| ![Sandbox trace](docs/screenshots/app/15-sandbox-trace.png) | ![Dashboard](docs/screenshots/app/18-dashboard.png) |

| Behind the scenes: how CI/CD updates the site | Sandbox gallery |
|---|---|
| ![CI/CD](docs/screenshots/app/17-behind-cicd.png) | ![Gallery](docs/screenshots/app/16-sandbox-gallery.png) |

**Azure and pipeline** (add yours):

| What | Screenshot |
|---|---|
| `terraform apply` complete | `docs/screenshots/01-terraform-apply.png` |
| Resource group in the portal | `docs/screenshots/02-resource-group.png` |
| Role assignments (IAM) | `docs/screenshots/03-iam-roles.png` |
| Custom Vault Deployer role | `docs/screenshots/04-custom-role.png` |
| Federated credential on the GitHub identity | `docs/screenshots/05-federated-credential.png` |
| Storage account with key access disabled | `docs/screenshots/06-storage-keys-disabled.png` |
| Green pipeline run | `docs/screenshots/07-pipeline.png` |
| Smoke test output | `docs/screenshots/08-smoke-test.png` |
| App live on its Azure URL | `docs/screenshots/09-live-app.png` |
| Log Analytics query | `docs/screenshots/10-log-analytics.png` |
| Application Insights | `docs/screenshots/11-app-insights.png` |
| Progress rows in Table Storage | `docs/screenshots/12-table-storage.png` |
| Sandbox photo blob in the `sandbox` container | `docs/screenshots/13-blob-container.png` |
| Blob role scoped to the container | `docs/screenshots/14-blob-role-scope.png` |
| Lifecycle management rule | `docs/screenshots/15-lifecycle-rule.png` |
| Opening a blob URL directly → `PublicAccessNotPermitted` | `docs/screenshots/16-blob-private.png` |
| Analytics dashboard (live) | `docs/screenshots/17-dashboard-live.png` |

## 15. Editing the lessons

All content is in two YAML files, so you can add or change lessons without touching any code:

- **`app/vault/content/missions.yaml`**: story paragraphs, concept explanation, questions and per-option feedback
- **`app/vault/content/glossary.yaml`**: Jargon Buster terms. Add the word and its spellings under `aliases`, and it's automatically highlighted everywhere it appears

`pytest` checks the content too. A question with no correct answer, or an explanation longer than 25 words, fails CI before any student sees it.
