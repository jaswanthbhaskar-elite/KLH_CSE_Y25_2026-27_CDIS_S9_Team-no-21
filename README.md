# Cloud Disaster Recovery and Backup Automation

Academic implementation of **M1 (Cloud Foundations), M2 (Compute and Scaling), and M3 (Networking and Connectivity)**, alongside **CloudVault**, a local-first document workload intended for later disaster-recovery demonstrations. Both applications are independent projects in this repository. Terraform provisions an optional AWS foundation; it never runs automatically.

> **Scope:** The Cloud Recovery Dashboard remains read-only and defaults to `DEMO_MODE`. CloudVault runs as its own application on ports 8001/5174 and stores files locally. Cloud backups, recovery automation, failover, and data-loss simulation remain deferred to M4–M6.

## Cloud Recovery Dashboard

Requirements: Python 3.11+ and Node.js 20+.

```powershell
cd application\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

In another terminal:

```powershell
cd application\frontend
npm install
npm run dev
```

Open `http://localhost:5173`. The dashboard backend defaults to demo mode and does not need AWS credentials. For non-demo read-only AWS data, set `AWS_REGION` and `DEMO_MODE=false`; use an AWS profile or an attached IAM role rather than putting keys in the frontend.

## CloudVault

Use separate terminals for the independent FastAPI and Vite services:

```powershell
cd cloudvault\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

```powershell
cd cloudvault\frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Open `http://localhost:5174`. CloudVault stores SQLite metadata and document blobs under `cloudvault\storage\` by default. Its environment file configures storage paths and the upload limit. Supported formats are PDF, TXT, DOCX, XLSX, CSV, PNG, and JPG/JPEG; the default limit is 25 MiB.

CloudVault has no authentication and is intended for local development/demo use. Do not expose its backend or stored documents to an untrusted network.

## Repository map

- `infrastructure/terraform/` — VPC, two-AZ subnet layout, routing, S3 gateway endpoint, ALB, launch template, ASG, scaling policy.
- `infrastructure/scripts/` — network diagnostics and read-only AWS credential check.
- `application/backend/` and `application/frontend/` — Cloud Recovery Dashboard FastAPI API and React/Vite dashboard.
- `cloudvault/backend/` and `cloudvault/frontend/` — independent CloudVault FastAPI API and React/Vite document workspace.
- `cloudvault/storage/` — local SQLite metadata and document blobs (ignored except `.gitkeep`).
- `tests/` — dashboard and infrastructure diagnostics tests.
- `cloudvault/tests/` — CloudVault backend tests.
- `documentation/` — architecture, CloudVault API/storage, learning outcomes, deployment, testing, costs, and demo guidance.
- `backup/`, `recovery/`, `monitoring/` — reserved for later milestones.

## Validation

```powershell
.\application\backend\.venv\Scripts\python.exe -m pytest -q
cd application\frontend
npm ci
npm run build
cd ..\..\cloudvault
.\backend\.venv\Scripts\python.exe -m pytest -c pytest.ini -q
cd frontend
npm ci
npm run build
cd ..\..\infrastructure\terraform
terraform fmt -check -recursive
terraform init -backend=false
terraform validate
```

Terraform validation initializes/downloads the AWS provider but does not create resources. Never run `terraform apply` or `terraform destroy` as part of local validation. Full setup and deployment steps are in [documentation/deployment.md](documentation/deployment.md); cost and cleanup guidance is in [documentation/cost-estimation.md](documentation/cost-estimation.md).

CloudVault setup, storage and API details are documented in [documentation/cloudvault.md](documentation/cloudvault.md).

## Safety notes

- Default AWS region is `ap-south-1`; region remains configurable.
- NAT Gateway is disabled by default because it has recurring hourly and data-processing charges.
- Application instances are in private subnets and accept port 8080 only from the ALB security group. No SSH rule is created.
- The ALB serves HTTP by default. Configure a certificate ARN and DNS name to enable HTTPS before production use.
- Dashboard AWS calls are server-side and read-only; access depends on the IAM permissions granted to the backend identity.
- CloudVault is a separate application and does not import from or change the dashboard.
- Terraform provisions billable infrastructure only after an operator explicitly reviews and applies it.
