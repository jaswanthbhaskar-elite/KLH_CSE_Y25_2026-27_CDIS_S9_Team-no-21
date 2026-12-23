# Review demonstration script

1. **CO1 — Foundations:** Show the provider region, VPC CIDR, two public/private subnets and AZ assignment, IGW route, private route tables, and resource tags.
2. **CO2 — Compute:** Show launch template and standard-library Linux health service, target group `/health`, ASG bounds, CPU target tracking, and the dashboard's Compute page. Explain that desired capacity is configurable and zero is supported to reduce cost.
3. **CO3 — Networking:** Show subnet layout, SG rule from ALB SG to app port, absence of SSH ingress, NACLs, S3 gateway endpoint, and the disabled-by-default NAT option.
4. **Dashboard:** Start FastAPI and Vite locally in demo mode. Browse Overview, Compute, Networking, and Activity; point out demo-mode status. No AWS credentials are needed in browser or demo mode.
5. **Diagnostics and testing:** Run backend tests, frontend build, Terraform format/validation, and `network_diagnostics.py` against a reachable URL. Explain what network perspective the diagnostic host represents.
6. **Security / cost:** Discuss IAM read-only server-side access, the unauthenticated backend limitation, HTTP default, ALB/EC2 hourly costs, optional NAT charges, and explicit manual approval before Terraform apply.
7. **Scope boundary:** Identify `backup/` and `recovery/` as future placeholders. This implementation does not claim backup automation, recovery orchestration, cross-region failover, or a successful AWS deployment.
