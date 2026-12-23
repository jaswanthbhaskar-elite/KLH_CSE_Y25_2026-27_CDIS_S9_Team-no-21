# CO1–CO3 learning outcome mapping

| Outcome | Implemented evidence | Demonstration |
|---|---|---|
| CO1 / M1: Cloud foundations | Configurable AWS provider and tags; custom VPC; multi-AZ public/private subnets; IGW; route tables; EC2-based application foundation; architecture, shared responsibility, and service/deployment-model documentation | Review Terraform network resources, outputs and [architecture.md](architecture.md) |
| CO2 / M2: Compute and scaling | Launch template with configurable instance type and encrypted gp3 root; Linux user-data service; ALB and health target; ASG capacity variables; CPU target-tracking policy; compute/cost notes | Inspect launch template and ASG in Terraform; review the dashboard Compute page |
| CO3 / M3: Networking and connectivity | Non-overlapping subnet allocation checks; two-AZ public/private separation; least-privilege SGs; custom NACLs; IGW and S3 Gateway Endpoint; optional NAT disabled by default; ALB DNS and health checks; diagnostics scripts | Review dashboard Networking page; run the diagnostic commands from [testing.md](testing.md) |

## AWS Shared Responsibility Model

**AWS is responsible for** physical facilities, hardware, foundational networking, and managed-service infrastructure (including the managed control plane for EC2, VPC, ELB, and S3). **The customer is responsible for** account identity and access, data and application code, guest OS configuration and patching on EC2, VPC topology, inbound/outbound rules, encryption configuration, credentials, deployment choices, and monitoring/response. Responsibilities for managed services are shared and vary by service; the AWS Well-Architected documentation should be consulted for a real deployment.

## AWS Well-Architected Framework mapping

- **Operational Excellence:** Terraform definitions, repeatable user-data bootstrap, health checks, diagnostics, and explicit validation/cleanup instructions.
- **Security:** IAM role/profile based credential use, private instances, IMDSv2 required, encrypted root EBS, security-group source restriction, no SSH rule, and TLS-ready ALB configuration.
- **Reliability:** two AZs, ALB health checks, ASG health replacement, and target tracking. This is not a cross-region disaster-recovery design.
- **Performance Efficiency:** horizontal scale from CloudWatch CPU target tracking and a configurable EC2 size. Defaults are deliberately small.
- **Cost Optimization:** no default NAT, one ASG with small bounds, small gp3 root volumes, and no automatic deployment. ALB and one desired EC2 instance still incur cost.
- **Sustainability:** modest baseline compute and explicit teardown instructions; scale only as required for the review.

These are design mappings, not claims of formal AWS Well-Architected review or certification.
