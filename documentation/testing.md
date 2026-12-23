# Testing and validation

## Local checks

From repository root, run:

```powershell
.\application\backend\.venv\Scripts\python.exe -m pytest -q
cd application\frontend
npm ci
npm run build
cd ..\..
cd infrastructure\terraform
terraform fmt -check -recursive
terraform init -backend=false
terraform validate
```

`terraform init` downloads provider metadata and the provider binary. It does not create AWS infrastructure. Do not run `terraform apply` or `terraform destroy` for validation.

## Network diagnostics

From a host with reachability to the endpoint, run:

```powershell
python infrastructure\scripts\network_diagnostics.py http://<load-balancer-dns-name>
```

The script reports DNS resolution, TCP connection, HTTP response, and `/health` response. Exit code is non-zero when a check fails. Run from an appropriate VPC-connected or internet-connected machine; a local result does not prove that other networks can reach the endpoint.

## AWS identity check

```powershell
python infrastructure\scripts\aws_connectivity_check.py --region ap-south-1
```

This uses STS `GetCallerIdentity` and does not create or modify resources. It prints account and role/user ARN; handle terminal output as account metadata.

## Backend API

Dashboard tests verify its health response, demo inventory shape, and page endpoint response shape. Set `DEMO_MODE=false` only when intentionally testing against an AWS account with read-only permissions. AWS permission/network errors are expected to appear as visible dashboard warnings; they are not treated as a successful inventory.

CloudVault is tested independently from `cloudvault/`:

```powershell
cd cloudvault\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd ..
.\backend\.venv\Scripts\python.exe -m pytest -c pytest.ini -q
cd frontend
npm install
npm run build
```

CloudVault tests cover upload/list/download/delete, invalid and missing documents, checksums, version history, stats, and storage consistency. They use temporary storage and do not call AWS.

## Test boundaries

The app's `/api/diagnostics` performs local API and inventory-discovery checks; actual remote DNS/TCP/HTTP probing is intentionally a separate command-line tool. No cloud integration, deployment, load test, or paid-resource test is run automatically.
