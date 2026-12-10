resource "aws_instance" "this" {
  count         = var.instance_count
  ami           = var.ami_id
  instance_type = var.instance_type

  tags = merge(
    {
      Name        = "${var.environment}-cost-gate-${count.index}"
      Environment = var.environment
      Project     = "cost-gate"
    },
    var.include_owner_tag ? {
      Owner = "platform-engineering"
    } : {}
  )
}

resource "aws_s3_bucket" "this" {
  count  = var.create_s3_bucket ? 1 : 0
  bucket = var.s3_bucket_name

  tags = {
    Name        = var.s3_bucket_name
    Environment = var.environment
    Owner       = "platform-engineering"
    Project     = "cost-gate"
  }
}
