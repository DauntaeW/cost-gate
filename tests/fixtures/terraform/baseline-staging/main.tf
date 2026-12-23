module "scenario" {
  source = "../modules/cost-scenario"

  environment       = "staging"
  instance_type     = "t3.small"
  instance_count    = 1
  include_owner_tag = true
}
