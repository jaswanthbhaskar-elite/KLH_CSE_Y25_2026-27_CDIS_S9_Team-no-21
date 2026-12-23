# Architecture and service design

## M1–M3 topology

```text
Users / Reviewers
       |
  HTTP :80 (HTTPS :443 when ACM certificate configured)
       |
Public Application Load Balancer — public subnets in AZ-a and AZ-b
       |  Target group HTTP :8080 and /health checks
       +-------------------------------+
       |                               |
Private app subnet AZ-a          Private app subnet AZ-b
EC2 Auto Scaling Group           EC2 Auto Scaling Group
       |                               |
       +----- VPC S3 Gateway Endpoint -+
       |
  Optional NAT Gateway (one, disabled by default)

Backend dashboard API -- read-only AWS SDK calls --> EC2 / VPC / ELB / ASG APIs
React browser ---------- dashboard JSON ----------> FastAPI backend
```

CloudVault is a separate application in the same repository:

```text
Cloud Recovery Dashboard                   CloudVault
React :5173                                React :5174
    |                                          |
FastAPI :8000                              FastAPI :8001
    |                                          |
read-only AWS inventory APIs              SQLite + local filesystem
```

The applications are separately configured, installed, and launched. Neither imports modules from the other. CloudVault uses local SQLite and filesystem storage; the database path, blob path, and upload limit are configurable independently. The storage adapter is an extension point for a future object-storage backend. CloudVault does not create AWS resources or change the dashboard's `DEMO_MODE`.

The custom VPC defaults to `10.20.0.0/16`. Two `/24` public subnets host the internet-facing ALB; two different `/24` private subnets host the application Auto Scaling Group. All CIDRs are configurable. The VPC enables DNS hostnames and resolution. A regional S3 gateway endpoint is associated with all subnet route tables and has no hourly endpoint charge. There is deliberately no default NAT Gateway.

The EC2 bootstrap uses Python's standard-library HTTP server to serve `/health`; it does not download packages. Instances have no public IP and accept only application-port traffic from the ALB security group. No SSH rule is created. If external package downloads or outbound AWS service access are required later, choose a deliberate path (optional NAT, VPC endpoints, or a controlled deployment pipeline).

## Networking controls

- ALB security group: configurable internet CIDRs to HTTP; HTTPS opens only when a certificate ARN is supplied.
- Application security group: app port from the ALB security group, no inbound SSH.
- Custom stateless NACLs: public listener/ephemeral ingress and broad egress; private VPC app/ephemeral ingress and egress. Security groups remain the primary stateful boundary.
- Route tables: public default route to IGW; private routes remain local unless NAT is explicitly enabled; S3 prefix-list route via Gateway Endpoint.
- DNS: VPC DNS support/hostnames enabled; AWS ALB DNS name is an output. Route 53 alias/custom domain is a manual extension.

## AWS service choices

| Service | Purpose in M1–M3 | Notes |
|---|---|---|
| VPC, subnet, route table, IGW | Isolated network and public/private routing | CIDR space must not overlap connected networks |
| EC2, launch template, Auto Scaling | Linux app compute and replaceable instances | ASG supports 0..2 by default; desired 1 |
| Application Load Balancer | Public HTTP entry point and health routing | Billed while provisioned; use TLS for production |
| Security groups, NACLs | Stateful instance/ALB and subnet controls | No SSH ingress configured |
| S3 Gateway Endpoint | Private-route access to S3 | Endpoint itself has no hourly cost; S3 charges still apply |
| Optional NAT Gateway | Private outbound internet | Off by default; hourly plus data processing charges |
| FastAPI / Boto3 | Backend API and server-side inventory queries | IAM permissions determine visible resources |
| React / Vite | Dashboard UI and local demo mode | No AWS secrets or direct AWS calls in browser |
| CloudVault | Separate document workload for later recovery demonstrations | Local blobs, SQLite metadata, immutable versions; no backup automation |

## Deployment and service models

This design uses **IaaS** for VPC, EC2 and load balancing; AWS manages the underlying facilities and virtualization, while the project configures the OS-level service and network policy. A managed PaaS or serverless approach could reduce host operations but changes cost, networking, portability, and runtime control. AWS is the public-cloud deployment model; a private cloud or hybrid connection would require additional routing, identity, and operational controls not implemented here.

## Security boundaries and limitations

The Terraform application is a review/demo endpoint, not a production-hardened web application. HTTP is used when no ACM certificate is configured. Restrict ALB CIDRs or supply an ACM certificate before deployment in a shared environment. The backend API has no user authentication and should be bound to localhost for local development or placed behind an approved authenticated access layer in a deployed environment. Do not expose it directly to the internet.

An AWS API error is returned as an explicit warning with an empty inventory rather than pretending that inventory succeeded. The dashboard's diagnostics endpoint reports API-side inventory checks, while `network_diagnostics.py` performs client-side DNS/TCP/HTTP/health checks from the machine where it is run.

CloudVault API routes, independent local setup, schema, and milestone boundaries are documented in [cloudvault.md](cloudvault.md).
