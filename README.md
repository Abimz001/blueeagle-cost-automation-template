# BlueEagle Cost Optimisation Automation

You're an engineer on **BlueEagle**, the digital platform team at the **Northmere Department for Citizen Services** (a fictional government used for training). This repository is one of its hands-on projects, from [WandaPrep Academy](https://wandaprepacademy.com/).

**Start here:** the brief, the steps, the automatic checks and where you submit your evidence are in [Project Studio](https://wandaprepacademy.com/hands-on-labs/projects/blueeagle-cost-automation-templates/). This README describes what's in the repository and how to work with it; the steps live in Project Studio only, so there's one copy to follow.

- **Your branch:** `feature/WANP-13SS-<gitlab-username>`, where SS is your seat number. Project Studio shows your exact branch name.
- **Your merge request:** from your branch to `main`. Leave it open for review: `main` stays as the shipped starting point.

Reference material for the *Cost Discovery, Optimization & Event-Driven
Auto-Remediation* sprint. This is a starting point that proves each
mechanism out, not a finished deliverable. Every ARN, region, and
threshold is a placeholder to review and adjust, not a production setting.

## Architecture

![Architecture Diagram](blueeagle-cost-automation-templates.png)

## Getting the code

Clone `git@gitlab.com:wandaprep/blueeagle-cost-automation-templates.git`,
create your branch (see above) and push your work to it. Open a merge
request to `main` and leave it open for review.

## Provisioning a practice environment

`terraform/` contains a complete Terraform configuration that provisions
the baseline environment this brief assumes already exists - dev, uat,
and prod, each with their own small VPC and an always-on placeholder
instance, plus a realistic spread of seeded waste (unattached volumes, an
unused AMI, unused Elastic IPs, an unattached ENI, a stale pending VPC
peering connection, and log groups with no retention set) for Phase 1's
audit to find. It does not provision anything the brief asks you to build
yourself. See `terraform/README.md` for how to stand it up and tear it
down, and exactly which tag every resource carries.

## Structure

```
policies/   IAM policy JSON - least-privilege role for every Lambda function
lambda/     Python source for every cleanup/scheduling/housekeeping function
scripts/    The Phase 1 read-only inventory collector (run manually or via cron/CloudShell)
```

## Mapping back to the sprint brief

| Brief step | File(s) |
|---|---|
| Baseline environment (before Phase 1) | `terraform/` — see `terraform/README.md` |
| Phase 1 - inventory collection script | `scripts/collect_cost_inventory.py`, `policies/cost-inventory-collector-policy.json` |
| Phase 4 - `blueeagle-cost-cleanup-snapshots` | `lambda/cleanup_snapshots.py`, `policies/cleanup-snapshots-policy.json` |
| Phase 4 - `blueeagle-cost-cleanup-amis` | `lambda/cleanup_amis.py`, `policies/cleanup-amis-policy.json` |
| Phase 4 - `blueeagle-cost-cleanup-unattached-volumes` | `lambda/cleanup_unattached_volumes.py`, `policies/cleanup-unattached-volumes-policy.json` |
| Phase 4 - `blueeagle-cost-release-unused-eips` | `lambda/release_unused_eips.py`, `policies/release-unused-eips-policy.json` |
| Phase 4 - `blueeagle-cost-cleanup-transit-gateway` | `lambda/cleanup_transit_gateway.py`, `policies/cleanup-transit-gateway-policy.json` |
| Phase 4 - `blueeagle-cost-cleanup-vpc-resources` | `lambda/cleanup_vpc_resources.py`, `policies/cleanup-vpc-resources-policy.json` |
| Phase 4 - `blueeagle-cost-stop-nonprod` / `blueeagle-cost-start-nonprod` | `lambda/stop_nonprod.py`, `lambda/start_nonprod.py`, `lambda/nonprod_schedule_helper.py`, `policies/stop-start-nonprod-policy.json` |
| Phase 4 - `blueeagle-cost-log-retention-enforcer` | `lambda/log_retention_enforcer.py`, `policies/log-retention-enforcer-policy.json` |
| Phase 4 - `blueeagle-cost-idle-elb-alert` | `lambda/idle_elb_alert.py`, `policies/idle-elb-alert-policy.json` |
| Every function's trust relationship | `policies/remediation-role-trust-policy.json` |

## Detect &#8594; inventory &#8594; terminate

`cleanup_transit_gateway.py`, `cleanup_vpc_resources.py`, and
`release_unused_eips.py` all follow the same three-step order, every run:

1. **Detect** every relevant resource in the account
2. **Inventory** the full result to `blueeagle-cost-inventory-<account-id>`
   in S3 (under `transit-gateway/`, `vpc-resources/`, and `eips/`
   respectively) - this write happens *before* anything is touched, so
   there's always a record of exactly what existed the moment before a
   deletion call ran
3. **Terminate** only the subset that's actually safe to automate

What counts as "safe to automate" is deliberately narrow:

| Resource | Auto-deleted? | Why |
|---|---|---|
| Unattached ENI | Yes | Not in use by anything; low blast radius |
| VPC peering connection stuck in `pending-acceptance` | Yes | An abandoned handshake nobody ever accepted |
| Active VPC peering connection | **No - alert only** | Might still be in use even if traffic looks low |
| NAT Gateway | **No - alert only, ever** | Backs connectivity for a whole subnet; a wrong call here is an outage |
| Orphaned Transit Gateway attachment (stale state) | Yes | Already dead, just needs cleaning up |
| Transit Gateway itself | **No - alert only, ever** | Backbone routing infra for potentially many VPCs/accounts |
| Unused Elastic IP | Yes | Not associated with anything; AWS bills for it regardless |

`policies/cleanup-vpc-resources-policy.json` has no `ec2:DeleteNatGateway`
action anywhere in it - that's not an oversight, it means the role
physically cannot delete a NAT Gateway even if the code changed later.

## The inventory script's output is the Cost Findings Register's raw material

`scripts/collect_cost_inventory.py` is read-only end to end - the only
write call in the whole file is the final upload of its own JSON report to
`blueeagle-cost-inventory-<account-id>` in S3, under a dated key
(`inventory/YYYY-MM-DD/cost-inventory.json`). Run it once for your initial
audit, then re-run it weekly - the register should track drift over time,
not just capture a single moment. Turning this same logic into a scheduled
Lambda (the same pattern as everything in `lambda/`) is a natural next step
once Phase 4 exists, but it starts here as a script deliberately, so you
can read its output before anything about it runs on a timer.

## The one rule that matters most

`lambda/nonprod_schedule_helper.py` hard-codes the dev/uat-only scope for
the stop/start functions - `NONPROD_ENVIRONMENTS = {"dev", "uat"}` - and
re-checks explicitly that a resource isn't tagged `Environment=prod` even
after an already-scoped API filter. That redundancy is deliberate. If
you're adapting this code, do not refactor that check away to make the
function "simpler" - it's the single most important line in this repo.

## Safety controls every function shares

- **`DRY_RUN`** (default `true`) - every function logs what it would do
  before it's ever allowed to actually do it. Flip to `false` only after
  reviewing a dry-run report.
- **`blueeagle-keep=true`** - every deletion/stop function checks for this
  tag first and skips the resource if present.
- **Notification, always** - every function publishes a run summary to
  `blueeagle-cost-alerts` (SNS) whether it's in dry-run or live mode, and
  every action is in the function's own CloudWatch Log group.
- **Snapshot before delete** - `cleanup_unattached_volumes.py` takes a
  safety snapshot before deleting a volume, specifically so a mistaken
  deletion is recoverable.

## Environment variables to set per function

| Variable | Used by | Purpose |
|---|---|---|
| `ALERT_TOPIC_ARN` | every function | the `blueeagle-cost-alerts` SNS topic |
| `INVENTORY_BUCKET` | `release_unused_eips.py`, `cleanup_transit_gateway.py`, `cleanup_vpc_resources.py` | the `blueeagle-cost-inventory-<account-id>` bucket |
| `DRY_RUN` | every function except the log retention enforcer | `"true"` or `"false"` |
| `SNAPSHOT_MAX_AGE_DAYS` | `cleanup_snapshots.py` | age threshold in days |
| `AMI_MAX_AGE_DAYS` | `cleanup_amis.py` | age threshold in days |
| `VOLUME_MAX_AGE_DAYS` | `cleanup_unattached_volumes.py` | age threshold in days |
| `PEERING_PENDING_MAX_AGE_DAYS` | `cleanup_vpc_resources.py` | how long a pending-acceptance peering can sit before it's treated as abandoned |
| `NAT_GATEWAY_LOOKBACK_DAYS`, `NAT_GATEWAY_BYTES_THRESHOLD` | `cleanup_vpc_resources.py` | idle-NAT-Gateway alert sensitivity (alert only, never deletes) |
| `DEFAULT_RETENTION_DAYS` | `log_retention_enforcer.py` | retention to apply where none is set |
| `LOOKBACK_DAYS`, `REQUEST_THRESHOLD` | `idle_elb_alert.py` | idle-detection window and sensitivity |

None of this code has been executed against a real AWS account as part of
producing this reference - review the boto3 calls against the current API
before relying on them, especially the RDS stop/start calls, which have
engine-specific quirks (not every RDS engine supports being stopped).
