variable "aws_region" {
  description = "AWS deployment region."
  type        = string
  default     = "ap-south-1"
}

variable "project_name" {
  description = "Short project identifier used in resource names and tags."
  type        = string
  default     = "cloud-dr"
}

variable "environment" {
  description = "Deployment environment."
  type        = string
  default     = "demo"
}

variable "vpc_cidr" {
  description = "RFC1918 VPC CIDR. The allocated /24 subnets are checked for containment and overlap."
  type        = string
  default     = "10.20.0.0/16"
  validation {
    condition     = can(cidrhost(var.vpc_cidr, 0))
    error_message = "vpc_cidr must be a valid CIDR block."
  }
}

variable "public_subnet_cidrs" {
  description = "Two non-overlapping public subnet CIDRs."
  type        = list(string)
  default     = ["10.20.1.0/24", "10.20.2.0/24"]
  validation {
    condition     = length(var.public_subnet_cidrs) == 2 && alltrue([for cidr in var.public_subnet_cidrs : can(cidrhost(cidr, 0))])
    error_message = "Provide exactly two valid public subnet CIDR blocks."
  }
}

variable "private_subnet_cidrs" {
  description = "Two non-overlapping private subnet CIDRs."
  type        = list(string)
  default     = ["10.20.11.0/24", "10.20.12.0/24"]
  validation {
    condition     = length(var.private_subnet_cidrs) == 2 && alltrue([for cidr in var.private_subnet_cidrs : can(cidrhost(cidr, 0))])
    error_message = "Provide exactly two valid private subnet CIDR blocks."
  }
}

variable "instance_type" {
  description = "EC2 instance type for the application ASG."
  type        = string
  default     = "t3.micro"
}

variable "min_size" {
  description = "Minimum number of application instances. Zero avoids always-running compute."
  type        = number
  default     = 0
  validation {
    condition     = var.min_size >= 0
    error_message = "min_size must be zero or greater."
  }
}

variable "desired_capacity" {
  description = "Initial desired capacity. Set to 1 to keep the demo endpoint available."
  type        = number
  default     = 1
  validation {
    condition     = var.desired_capacity >= 0
    error_message = "desired_capacity must be zero or greater."
  }
}

variable "max_size" {
  description = "Maximum number of application instances."
  type        = number
  default     = 2
  validation {
    condition     = var.max_size >= 1
    error_message = "max_size must be at least one."
  }
}

variable "enable_nat_gateway" {
  description = "Create one NAT Gateway for private subnet internet egress (hourly and data charges apply)."
  type        = bool
  default     = false
}

variable "alb_certificate_arn" {
  description = "Optional ACM certificate ARN for an HTTPS listener."
  type        = string
  default     = ""
}

variable "health_check_path" {
  description = "HTTP health endpoint served by application instances."
  type        = string
  default     = "/health"
}

variable "app_port" {
  description = "Application HTTP port."
  type        = number
  default     = 8080
}

variable "allowed_http_cidrs" {
  description = "Sources allowed to access the public HTTP listener."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

variable "allowed_https_cidrs" {
  description = "Sources allowed to access the HTTPS listener when a certificate is configured."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

variable "admin_ssh_cidr" {
  description = "Reserved trusted admin CIDR. No SSH listener/rule is created; administer private instances through an approved private access path."
  type        = string
  default     = ""
}

variable "health_check_grace_period" {
  description = "ASG health-check grace period in seconds."
  type        = number
  default     = 180
}

variable "cpu_target_value" {
  description = "Average CPU target for target tracking."
  type        = number
  default     = 60
}

variable "availability_zone_count" {
  description = "Number of AZs used by public and private subnets."
  type        = number
  default     = 2
  validation {
    condition     = var.availability_zone_count == 2
    error_message = "This project requires exactly two Availability Zones."
  }
}

variable "root_volume_size" {
  description = "Root EBS volume size in GiB."
  type        = number
  default     = 8
  validation {
    condition     = var.root_volume_size >= 8
    error_message = "root_volume_size must be at least 8 GiB."
  }
}

variable "tags" {
  description = "Additional resource tags."
  type        = map(string)
  default     = {}
}

locals {
  subnet_cidrs = concat(var.public_subnet_cidrs, var.private_subnet_cidrs)
  common_tags  = merge(var.tags, { Project = var.project_name, Environment = var.environment })
}
