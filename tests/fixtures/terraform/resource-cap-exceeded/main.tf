module "scenario" {
  source = "../modules/cost-scenario"

  environment       = "dev"
  instance_type     = "t3.large"
  instance_count    = 1
  include_owner_tag = true
  create_s3_bucket  = false
}