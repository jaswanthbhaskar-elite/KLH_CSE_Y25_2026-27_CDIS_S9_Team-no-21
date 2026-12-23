output "aws_region" {
  description = "Provisioned region."
  value       = data.aws_region.current.name
}

output "vpc_id" {
  description = "VPC identifier."
  value       = aws_vpc.main.id
}

output "vpc_cidr" {
  description = "VPC CIDR."
  value       = aws_vpc.main.cidr_block
}

output "public_subnet_ids" {
  description = "Public ALB subnet IDs."
  value       = aws_subnet.public[*].id
}

output "private_subnet_ids" {
  description = "Private application subnet IDs."
  value       = aws_subnet.private[*].id
}

output "load_balancer_dns_name" {
  description = "DNS name of the public ALB."
  value       = aws_lb.application.dns_name
}

output "application_url" {
  description = "HTTP URL, or HTTPS when an ACM certificate is configured."
  value       = "${var.alb_certificate_arn == "" ? "http" : "https"}://${aws_lb.application.dns_name}"
}

output "nat_gateway_enabled" {
  description = "Whether optional NAT egress is enabled."
  value       = var.enable_nat_gateway
}
