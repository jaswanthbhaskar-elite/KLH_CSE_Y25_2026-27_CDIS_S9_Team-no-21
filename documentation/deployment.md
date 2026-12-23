# Deployment guide

## Prerequisites

- Terraform 1.5+ and AWS CLI v2.
- An AWS account with permission to create the resources shown by Terraform and read the managed EC2 AMI parameter.
- An AWS CLI profile or an approved workload identity. Do not use long-lived access keys in source files or the frontend.
- A non-overlapping VPC CIDR for the account/network environment.

## Local dashboard (no AWS required)

Follow the quick-start commands in the repository [README](../README.md). Backend default `DEMO_MODE=true` returns clearly labeled sample inventory. The API listens on local development port 8000 and Vite on port 5173. CORS allows only the configured frontend origin(s).

## Review and provision the AWS foundation

1. Review the region, cost document, account permissions, trusted access CIDRs, and VPC CIDR.
2. Authenticate using an existing named profile or the host's IAM role, for example `aws configure sso` or an institution-approved identity flow. Do not place keys in Terraform variables.
3. In `infrastructure/terraform`, copy `terraform.tfvars.example` to `terraform.tfvars` and adjust values. Keep `enable_nat_gateway = false` unless a documented requirement justifies recurring NAT costs. Set `desired_capacity = 0` to avoid always-running EC2 (the ALB will report no healthy targets).
4. Run `terraform fmt -recursive`, `terraform init`, `terraform validate`, and `terraform plan`. Inspect the full plan, region, account, CIDR, capacity, and billable resources.
5. Apply only after a human reviewer approves the plan. **No apply or destroy is part of project setup or validation.**
6. Capture `terraform output application_url`; the endpoint uses HTTP without a certificate. In production, configure an ACM certificate and DNS, restrict ingress, and place the dashboard backend behind authentication.
7. For live dashboard inventory, run the backend with `DEMO_MODE=false`, `AWS_REGION` set to the target region, and a read-only AWS profile/role. Do not open the backend directly to the internet.

With NAT disabled, EC2 user-data still starts the bundled Python service, but private instances cannot access arbitrary public internet endpoints. A VPC S3 gateway endpoint supports S3 routes only. Do not assume a package installer or external downloads will work.

## IAM guidance for dashboard

Grant only the read permissions required to list/describe EC2 VPCs, subnets, security groups and instances, ELBv2 load balancers/target groups/health, and Auto Scaling groups. Use a scoped IAM policy where possible. AWS SDK credentials are resolved only server-side via standard credential chain/profile/instance role. The app does not expose credentials or execute AWS mutations.

## Cleanup

When and only when an operator has verified the correct workspace/state and approved resource removal, run `terraform plan -destroy` and review it, then use `terraform destroy`. Destroying may interrupt active access and is outside automated project commands. Check for leftovers (EBS volumes, Elastic IPs, load balancers, NAT gateways) and unexpected resources in the account. No resources are created by this repository until manually applied.
