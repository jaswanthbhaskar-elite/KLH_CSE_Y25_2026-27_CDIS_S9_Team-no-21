# Troubleshooting

## Dashboard cannot reach backend

- Start Uvicorn from `application/backend`: `uvicorn app.main:app --reload`.
- Confirm `http://127.0.0.1:8000/api/health` responds.
- Set `VITE_API_BASE_URL` to the backend URL and restart Vite if it differs from localhost.
- Ensure backend `CORS_ORIGINS` includes the exact Vite origin, including port.

## AWS inventory is missing or warning

- Default `DEMO_MODE=true` intentionally returns mock data; it is not evidence of AWS deployment.
- For live mode set `DEMO_MODE=false`, the correct `AWS_REGION`, and use a valid AWS profile or attached IAM role.
- Check the server-side backend process identity and grant only required read/describe permissions. Never paste credentials into the UI.
- Check AWS CLI identity with `aws sts get-caller-identity` or run `infrastructure/scripts/aws_connectivity_check.py`.
- Inspect visible API warning details; denied APIs may make inventory incomplete.

## Terraform validation or plan fails

- Confirm Terraform 1.5+, network access for provider initialization, and AWS credentials for a plan that reads remote data.
- Check VPC and subnet CIDRs are contained, unique, and don't overlap connected networks.
- Confirm `min_size <= desired_capacity <= max_size`, with exactly two public and two private subnets.
- Confirm the selected region has two available AZs and the public ALB subnets are in distinct zones.
- Confirm any ACM certificate is issued/available in the same region; a certificate ARN enables HTTPS and HTTP-to-HTTPS redirect.
- A plan may require credentials/provider API permissions. Validation of the configuration alone is not proof of permission to deploy.

## Target health check fails

- Check ASG instance status, user-data/cloud-init and `cloud-dr-health.service` logs using an approved private access path.
- Confirm the target group's path `/health` and port 8080 match user-data and Terraform.
- Confirm application SG inbound is from the ALB security group and NACL permits app/ephemeral return traffic.
- With no NAT, do not depend on package installation or internet downloads during bootstrap.

## Diagnostics fail

- DNS failure: verify hostname, resolver configuration, VPC DNS settings, and route/network access.
- TCP failure: check listener port, SG/NACL rules, routes, and whether the target is reachable from the diagnostic host.
- HTTP/health failure: inspect ALB listener/target health and the app service endpoint.
- Results reflect only the network location where the script runs; retry from a host with intended client reachability.
