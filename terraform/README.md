# terraform/ — Baseline Environment for the Cost Sprint

This provisions the account this sprint's brief assumes already exists: a
single AWS account with **dev, uat, and prod** side by side, each with its
own small VPC, one always-on placeholder instance, and a realistic spread
of the exact waste Phase 1's audit is meant to find. It does not
provision anything the brief asks you to build yourself (the Lambda
functions, EventBridge schedules, Budgets, Config rules, the SCP
guardrail, or the `blueeagle-cost-inventory`/`blueeagle-cost-alerts`
resources your own automation creates).

## Every resource is tagged with exactly one Environment

Every resource in this configuration - VPCs, subnets, route tables,
security groups, IAM roles, instances, volumes, snapshots, EIPs, ENIs,
the peering connection, log groups - carries an explicit `Environment`
tag of `dev`, `uat`, or `prod`. There's no shared/ambiguous tier: dev, uat,
and prod each get their own VPC specifically so nothing has to guess which
environment it belongs to. `Project`, `ManagedBy`, and `Owner` are applied
account-wide via the provider's `default_tags`; `Environment` is set
explicitly on every individual resource because it's the one tag that
genuinely varies here.

## Seeded findings (do not "fix" these by editing the Terraform)

| Finding | Environment | Where | Caught by |
|---|---|---|---|
| Instance running around the clock | dev, uat, prod | `compute_*.tf` | blueeagle-cost-stop-nonprod (dev/uat only - prod must be excluded) |
| gp2 root volume (migration candidate) | dev | `compute_dev.tf` | Phase 1 audit, Phase 3 gp3 migration |
| Unattached EBS volume | dev, uat | `waste_dev.tf`, `waste_uat.tf` | blueeagle-cost-cleanup-unattached-volumes |
| Old EBS snapshot | dev | `waste_dev.tf` | blueeagle-cost-cleanup-snapshots |
| AMI with no instance launched from it | dev | `compute_dev.tf` | blueeagle-cost-cleanup-amis |
| Unused Elastic IP | dev, uat, prod | `waste_*.tf` | blueeagle-cost-release-unused-eips |
| Unattached ENI | dev | `waste_dev.tf` | blueeagle-cost-cleanup-vpc-resources |
| VPC peering stuck in pending-acceptance | dev/uat | `peering.tf` | blueeagle-cost-cleanup-vpc-resources |
| CloudWatch Log Group, no retention set | dev, uat, prod | `logging.tf` | blueeagle-cost-log-retention-enforcer |
| Idle NAT Gateway (optional, off by default) | dev | `optional_expensive_demo.tf` | blueeagle-cost-cleanup-vpc-resources (alert-only) |
| Orphaned Transit Gateway attachment (optional, off by default) | dev | `optional_expensive_demo.tf` | blueeagle-cost-cleanup-transit-gateway |

## A practical limitation worth knowing before you test the age-based functions

Everything here is created the moment you run `terraform apply` - so a
freshly-applied snapshot is 0 days old, not the 30+ days
`blueeagle-cost-cleanup-snapshots` looks for by default. To actually see
an age-based function fire without waiting a month, either:

- Temporarily lower that function's age-threshold environment variable
  (e.g. `SNAPSHOT_MAX_AGE_DAYS=0`) when you invoke it for testing, or
- Note the finding by inspection during Phase 1 and treat the live test
  in Phase-validation as a dry-run confirmation of the *logic*, not the
  age math

This isn't a bug in the seeded environment - it's just a real limit of
provisioning "old" things freshly.

## Prerequisites

- Terraform >= 1.5.0
- AWS credentials with enough access to create VPCs, EC2, IAM roles,
  EBS/EIP/ENI resources, and CloudWatch Log Groups - broader than the
  Step 0 least-privilege user described in the brief. Provision this
  baseline first with your normal account access, then create and switch
  to the Step 0 user for the actual sprint work.

## Provisioning

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars
# edit terraform.tfvars - at minimum, set owner_tag

terraform init
terraform plan
terraform apply
```

## Cost

Four `t3.micro`-class instances (dev app, dev legacy, uat app, prod app),
a handful of EBS volumes/snapshots, a few unused EIPs, and some log
groups. None of this is expensive, but none of it is free forever either
- EIPs not attached to a running instance and EC2 instance hours both
bill continuously. The two things that would meaningfully change that (a
NAT Gateway, a Transit Gateway attachment) are off by default for exactly
that reason - see `create_demo_nat_gateway` and
`create_demo_transit_gateway` in `variables.tf`.

## Tearing it down

```bash
cd terraform
terraform destroy
```

If you turned on either demo toggle, flip it back to `false` in
`terraform.tfvars` and `apply` before you `destroy` - it's cleaner to let
Terraform remove them deliberately rather than relying on destroy to
catch everything in one pass.
