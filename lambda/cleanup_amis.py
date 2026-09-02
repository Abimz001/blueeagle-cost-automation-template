"""
blueeagle-cost-cleanup-amis

Trigger: EventBridge Scheduled Rule (daily cron).

Action: finds self-owned AMIs older than AMI_MAX_AGE_DAYS with no currently
running instance launched from them, deregisters the AMI, and deletes its
backing EBS snapshots. Respects blueeagle-keep=true on the AMI itself.

Safety: defaults to dry-run. Least-privilege role: see
policies/cleanup-amis-policy.json.
"""
import os
import re
import boto3
from datetime import datetime, timezone

ec2 = boto3.client("ec2")
sns = boto3.client("sns")

ALERT_TOPIC_ARN = os.environ["ALERT_TOPIC_ARN"]
MAX_AGE_DAYS = int(os.environ.get("AMI_MAX_AGE_DAYS", "90"))
DRY_RUN = os.environ.get("DRY_RUN", "true").lower() != "false"


def lambda_handler(event, context):
    images = ec2.describe_images(Owners=["self"])["Images"]
    in_use_image_ids = get_in_use_image_ids()
    now = datetime.now(timezone.utc)

    deregistered, kept, skipped = [], [], []

    for image in images:
        image_id = image["ImageId"]
        tags = {t["Key"]: t["Value"] for t in image.get("Tags", [])}

        if tags.get("blueeagle-keep", "").lower() == "true":
            kept.append(image_id)
            continue

        if image_id in in_use_image_ids:
            skipped.append(f"{image_id} (in use by a running instance)")
            continue

        creation_date = datetime.strptime(image["CreationDate"], "%Y-%m-%dT%H:%M:%S.%f%z")
        age_days = (now - creation_date).days
        if age_days < MAX_AGE_DAYS:
            skipped.append(f"{image_id} (age {age_days}d, under threshold)")
            continue

        snapshot_ids = extract_backing_snapshot_ids(image)

        if DRY_RUN:
            deregistered.append(f"{image_id} + snapshots {snapshot_ids} (age {age_days}d) [DRY RUN]")
        else:
            ec2.deregister_image(ImageId=image_id)
            for snap_id in snapshot_ids:
                ec2.delete_snapshot(SnapshotId=snap_id)
            deregistered.append(f"{image_id} + snapshots {snapshot_ids} (age {age_days}d) [DELETED]")

    summary = (
        f"blueeagle-cost-cleanup-amis run (dry_run={DRY_RUN}):\n"
        f"  Deregistered/would-deregister: {len(deregistered)}\n{chr(10).join(deregistered) or '  (none)'}\n"
        f"  Kept (blueeagle-keep tag): {len(kept)}\n"
        f"  Skipped: {len(skipped)}"
    )
    sns.publish(TopicArn=ALERT_TOPIC_ARN, Subject="AMI cleanup run", Message=summary)

    return {"deregistered_or_would": deregistered, "kept": kept, "skipped": skipped}


def get_in_use_image_ids():
    reservations = ec2.describe_instances(
        Filters=[{"Name": "instance-state-name", "Values": ["running", "stopped", "pending", "stopping"]}]
    )["Reservations"]
    return {
        instance["ImageId"]
        for reservation in reservations
        for instance in reservation["Instances"]
    }


def extract_backing_snapshot_ids(image):
    return [
        mapping["Ebs"]["SnapshotId"]
        for mapping in image.get("BlockDeviceMappings", [])
        if "Ebs" in mapping and "SnapshotId" in mapping["Ebs"]
    ]
