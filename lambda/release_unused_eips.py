"""
blueeagle-cost-release-unused-eips

Trigger: EventBridge Scheduled Rule (daily cron).

Action: detect -> inventory -> terminate, same order as the Transit
Gateway and VPC-resources functions. Finds Elastic IPs with no associated
instance or network interface, writes the full inventory to S3 BEFORE
releasing anything, then releases the ones that are actually unused. AWS
charges for an EIP that isn't attached to a running resource, so these are
pure waste the moment they're orphaned.

Safety: defaults to dry-run. Respects blueeagle-keep=true. Least-privilege
role: see policies/release-unused-eips-policy.json.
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
INVENTORY_BUCKET = os.environ["INVENTORY_BUCKET"]
DRY_RUN = os.environ.get("DRY_RUN", "true").lower() != "false"


def lambda_handler(event, context):
    account_id = sts.get_caller_identity()["Account"]
    now = datetime.now(timezone.utc)

    addresses = ec2.describe_addresses()["Addresses"]

    inventory = {
        "generated_at": now.isoformat(),
        "account_id": account_id,
        "addresses": [
            {
                "public_ip": a.get("PublicIp"),
                "allocation_id": a.get("AllocationId"),
                "associated": bool(a.get("AssociationId") or a.get("InstanceId") or a.get("NetworkInterfaceId")),
                "tags": {t["Key"]: t["Value"] for t in a.get("Tags", [])},
            }
            for a in addresses
        ],
    }

    key = f"eips/{now.strftime('%Y-%m-%d')}/eip-inventory-{now.strftime('%H%M%S')}.json"
    s3.put_object(
        Bucket=INVENTORY_BUCKET,
        Key=key,
        Body=json.dumps(inventory, indent=2, default=str).encode("utf-8"),
        ContentType="application/json",
    )

    released, kept, skipped = [], [], []

    for address in inventory["addresses"]:
        public_ip = address["public_ip"]
        allocation_id = address["allocation_id"]

        if address["tags"].get("blueeagle-keep", "").lower() == "true":
            kept.append(public_ip)
            continue

        if address["associated"]:
            skipped.append(f"{public_ip} (still associated)")
            continue

        if not allocation_id:
            skipped.append(f"{public_ip} (EC2-Classic address, no allocation ID - skipping)")
            continue

        if DRY_RUN:
            released.append(f"{public_ip} ({allocation_id}) [DRY RUN]")
        else:
            ec2.release_address(AllocationId=allocation_id)
            released.append(f"{public_ip} ({allocation_id}) [RELEASED]")

    summary = (
        f"blueeagle-cost-release-unused-eips run (dry_run={DRY_RUN}):\n"
        f"  Inventory written to s3://{INVENTORY_BUCKET}/{key}\n"
        f"  Released/would-release: {len(released)}\n{chr(10).join(released) or '  (none)'}\n"
        f"  Kept (blueeagle-keep tag): {len(kept)}\n"
        f"  Skipped: {len(skipped)}"
    )
    sns.publish(TopicArn=ALERT_TOPIC_ARN, Subject="Unused EIP cleanup run", Message=summary)

    return {"inventory_key": key, "released_or_would": released, "kept": kept, "skipped": skipped}
