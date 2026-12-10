variable "ami_id" {
  description = "Placeholder AMI ID for plan-only testing."
  type        = string
  default     = "ami-0123456789abcdef0"
}

variable "environment" {
  description = "Cost evaluation environment."
  type        = string

  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "Environment must be dev, staging, or prod."
  }
}

variable "instance_type" {
  description = "EC2 instance type used by the scenario."
  type        = string
  default     = "t3.micro"
}

variable "instance_count" {
  description = "Number of EC2 instances."
  type        = number
  default     = 1

  validation {
    condition     = var.instance_count >= 0 && floor(var.instance_count) == var.instance_count
    error_message = "Instance count must be a non-negative integer."
  }
}

variable "include_owner_tag" {
  description = "Controls whether the Owner attribution tag is included."
  type        = bool
  default     = true
}

variable "create_s3_bucket" {
  description = "Whether the scenario creates an S3 bucket."
  type        = bool
  default     = false
}

variable "s3_bucket_name" {
  description = "Globally unique-style bucket name for plan-only testing."
  type        = string
  default     = "cost-gate-usage-fixture-example"
}
