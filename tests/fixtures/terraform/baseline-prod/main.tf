module "scenario" {
  source = "../modules/cost-scenario"

  environment       = "prod"
  instance_type     = "t3.medium"
  instance_count    = 2
  include_owner_tag = true
}
