# Cost estimation and controls

Exact prices depend on region, utilization, data transfer, and current AWS pricing. Use the AWS Pricing Calculator for an estimate before deployment; this document identifies cost drivers rather than guaranteeing a price.

| Resource | Billing behavior / cost watch |
|---|---|
| Application Load Balancer | Hourly while provisioned plus load-balancer capacity units and data processing; remains billable even with no healthy targets |
| EC2 ASG instances | Instance-hours and data transfer while running; default desired capacity 1 (`t3.micro`), min 0/max 2 |
| EBS root volumes | Provisioned gp3 GB-months while volumes exist; 8 GiB default per instance; confirm ASG termination cleanup |
| NAT Gateway (optional) | Hourly charge plus per-GB processing and potential data transfer; disabled by default |
| Elastic IP for NAT | May incur charge depending on AWS current pricing and association; allocated only when NAT enabled |
| S3 Gateway Endpoint | No hourly endpoint fee; S3 storage/requests/data transfer may still be billed |
| VPC, subnets, route tables, IGW, security groups, NACLs | These constructs generally have no direct hourly charge; data transfer and attached services can cost |
| ACM public certificate | Public certificates are generally no-cost for supported AWS-integrated services, subject to current terms; certificate does not remove ALB charges |
| CloudWatch Auto Scaling metrics | Standard metrics/policy behavior; additional detailed/custom metrics or alarms may incur charges |

## Conservative operation

- No default NAT Gateway, managed database, backup vault, or always-on monitoring stack is provisioned.
- The default ASG target capacity is one small instance so the sample ALB can return a healthy response. For a cost-minimized plan, set `desired_capacity = 0` (and `min_size = 0`); the ALB still costs money and has no healthy targets.
- Apply only after inspecting a Terraform plan. Do not leave demo resources running after the review.
- Set maximum capacity to the smallest value suitable for the class demonstration.

## Estimate and teardown

Estimate ALB, EC2, EBS, data transfer, and optional NAT in the AWS Pricing Calculator for `ap-south-1`. Budget alerts are recommended at the account level but are not created by this project. After an approved demo, inspect and remove resources with a reviewed `terraform plan -destroy` and manual `terraform destroy`; verify the AWS console for leftover resources. Never delete or apply against an unverified workspace/state.
