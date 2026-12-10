module "scenario" {
  source = "../modules/cost-scenario"

  environment       = "dev"
  instance_type     = "t3.micro"
  instance_count    = 1
  include_owner_tag = false
  create_s3_bucket  = false
}