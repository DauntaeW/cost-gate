module "scenario" {
  source = "../modules/cost-scenario"

  environment       = "dev"
  instance_type     = "t3.medium"
  instance_count    = 4
  include_owner_tag = true
  create_s3_bucket  = false
}