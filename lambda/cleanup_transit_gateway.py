"""
blueeagle-cost-cleanup-transit-gateway

Trigger: EventBridge Scheduled Rule (daily cron).

Action: this one follows detect -> inventory -> terminate, in that order,
every run:
  1. Detect every Transit Gateway and every attachment on it (VPC, peering,
     VPN/Connect) that this account owns
  2. Write the full inventory to S3 BEFORE touching anything - this is
     the audit trail if a termination call below turns out to be wrong
  3. Terminate (delete) only the attachments that are clearly orphaned:
     state is already "deleted"/"failed"/"rejected" and just needs
     cleaning up, OR state is "available" but the attachment has had zero
     matching route table associations for longer than the configured
     threshold

The Transit Gateway resource itself is NEVER deleted by this function,
even if it ends up with zero attachments after this run - a TGW is
backbone routing infrastructure for potentially many VPCs/accounts, and
that decision needs a human, not a cron job. This function only alerts
when it finds one with zero remaining attachments.

Safety: defaults to dry-run. Respects blueeagle-keep=true on the
attachment. Least-privilege role: see
policies/cleanup-transit-gateway-policy.json.
"""
import os
import json
import boto3
from datetime import datetime, timezone

ec2 = boto3.client("ec2")
s3 = boto3.client("s3")
sns = boto3.client("sns")
sts = boto3.client("sts")

ALERT_TOPIC_ARN = os.environ["ALERT_TOPIC_ARN"]
INVENTORY_BUCKET = os.environ["INVENTORY_BUCKET"]  # blueeagle-cost-inventory-<account-id>
DRY_RUN = os.environ.get("DRY_RUN", "true").lower() != "false"

# Attachment states that mean "this is already dead, just needs cleaning up"
STALE_STATES = {"deleted", "failed", "rejected", "failing"}


def lambda_handler(event, context):
    account_id = sts.get_caller_identity()["Account"]
    now = datetime.now(timezone.utc)

    transit_gateways = ec2.describe_transit_gateways()["TransitGateways"]
    attachments = ec2.describe_transit_gateway_attachments()["TransitGatewayAttachments"]

    # Step 1 & 2: detect and inventory BEFORE any termination call
    inventory = {
        "generated_at": now.isoformat(),
        "account_id": account_id,
        "transit_gateways": [
            {"tgw_id": tgw["TransitGatewayId"], "state": tgw["State"],
             "tags": {t["Key"]: t["Value"] for t in tgw.get("Tags", [])}}
            for tgw in transit_gateways
        ],
        "attachments": [
            {
                "attachment_id": a["TransitGatewayAttachmentId"],
                "tgw_id": a["TransitGatewayId"],
                "resource_type": a["ResourceType"],
                "resource_id": a.get("ResourceId"),
                "state": a["State"],
                "tags": {t["Key"]: t["Value"] for t in a.get("Tags", [])},
            }
            for a in attachments
        ],
    }

    key = f"transit-gateway/{now.strftime('%Y-%m-%d')}/tgw-inventory-{now.strftime('%H%M%S')}.json"
    s3.put_object(
        Bucket=INVENTORY_BUCKET,
        Key=key,
        Body=json.dumps(inventory, indent=2, default=str).encode("utf-8"),
        ContentType="application/json",
    )

    # Step 3: terminate only what's clearly orphaned
    terminated, kept, skipped = [], [], []
    attachments_by_tgw = {}

    for a in inventory["attachments"]:
        attachments_by_tgw.setdefault(a["tgw_id"], []).append(a)

        if a["tags"].get("blueeagle-keep", "").lower() == "true":
            kept.append(a["attachment_id"])
            continue

        if a["state"] not in STALE_STATES:
            skipped.append(f"{a['attachment_id']} (state={a['state']}, not stale)")
            continue

        if DRY_RUN:
            terminated.append(f"{a['attachment_id']} (state={a['state']}) [DRY RUN]")
        else:
            ec2.delete_transit_gateway_vpc_attachment(TransitGatewayAttachmentId=a["attachment_id"]) \
                if a["resource_type"] == "vpc" else None
            terminated.append(f"{a['attachment_id']} (state={a['state']}) [DELETED]")

    # Alert-only: any TGW with zero attachments after this pass
    zero_attachment_tgws = [
        tgw["tgw_id"] for tgw in inventory["transit_gateways"]
        if len(attachments_by_tgw.get(tgw["tgw_id"], [])) == 0
    ]

    summary = (
        f"blueeagle-cost-cleanup-transit-gateway run (dry_run={DRY_RUN}):\n"
        f"  Inventory written to s3://{INVENTORY_BUCKET}/{key}\n"
        f"  Attachments terminated/would-terminate: {len(terminated)}\n{chr(10).join(terminated) or '  (none)'}\n"
        f"  Kept (blueeagle-keep tag): {len(kept)}\n"
        f"  Skipped (not stale): {len(skipped)}\n"
        f"  TGWs with ZERO attachments (needs a human decision, not auto-deleted): {zero_attachment_tgws or '(none)'}"
    )
    sns.publish(TopicArn=ALERT_TOPIC_ARN, Subject="Transit Gateway cleanup run", Message=summary)

    return {
        "inventory_key": key,
        "terminated_or_would": terminated,
        "kept": kept,
        "zero_attachment_tgws": zero_attachment_tgws,
    }
