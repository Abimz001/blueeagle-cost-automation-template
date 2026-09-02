"""
blueeagle-cost-cleanup-unattached-volumes

Trigger: EventBridge Scheduled Rule (daily cron).

Action: finds EBS volumes in the "available" (unattached) state whose
CreateTime is older than VOLUME_MAX_AGE_DAYS, takes a safety snapshot of
each one first, then deletes the volume. The safety snapshot is what makes
this recoverable if something gets deleted that shouldn't have been -
see the runbook for the restore procedure.

Safety: defaults to dry-run. Respects blueeagle-keep=true. Least-privilege
role: see policies/cleanup-unattached-volumes-policy.json.
"""
import os
import boto3
from datetime import datetime, timezone

ec2 = boto3.client("ec2")
sns = boto3.client("sns")

ALERT_TOPIC_ARN = os.environ["ALERT_TOPIC_ARN"]
MAX_AGE_DAYS = int(os.environ.get("VOLUME_MAX_AGE_DAYS", "14"))
DRY_RUN = os.environ.get("DRY_RUN", "true").lower() != "false"


def lambda_handler(event, context):
    volumes = ec2.describe_volumes(
        Filters=[{"Name": "status", "Values": ["available"]}]
    )["Volumes"]
    now = datetime.now(timezone.utc)

    deleted, kept, skipped = [], [], []

    for volume in volumes:
        volume_id = volume["VolumeId"]
        tags = {t["Key"]: t["Value"] for t in volume.get("Tags", [])}
        age_days = (now - volume["CreateTime"]).days

        if tags.get("blueeagle-keep", "").lower() == "true":
            kept.append(volume_id)
            continue

        if age_days < MAX_AGE_DAYS:
            skipped.append(f"{volume_id} (age {age_days}d, under threshold)")
            continue

        if DRY_RUN:
            deleted.append(f"{volume_id} (age {age_days}d) [DRY RUN - no snapshot taken, no deletion]")
            continue

        snapshot = ec2.create_snapshot(
            VolumeId=volume_id,
            Description=f"blueeagle-cost safety snapshot before deleting unattached volume {volume_id}",
            TagSpecifications=[{
                "ResourceType": "snapshot",
                "Tags": [{"Key": "Name", "Value": "blueeagle-cost-pre-delete-safety-snapshot"}],
            }],
        )
        ec2.get_waiter("snapshot_completed").wait(SnapshotIds=[snapshot["SnapshotId"]])
        ec2.delete_volume(VolumeId=volume_id)
        deleted.append(f"{volume_id} (age {age_days}d) [DELETED - safety snapshot {snapshot['SnapshotId']}]")

    summary = (
        f"blueeagle-cost-cleanup-unattached-volumes run (dry_run={DRY_RUN}):\n"
        f"  Deleted/would-delete: {len(deleted)}\n{chr(10).join(deleted) or '  (none)'}\n"
        f"  Kept (blueeagle-keep tag): {len(kept)}\n"
        f"  Skipped: {len(skipped)}"
    )
    sns.publish(TopicArn=ALERT_TOPIC_ARN, Subject="Unattached volume cleanup run", Message=summary)

    return {"deleted_or_would": deleted, "kept": kept, "skipped": skipped}
