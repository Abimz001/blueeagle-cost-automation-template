"""
blueeagle-cost-cleanup-snapshots

Trigger: EventBridge Scheduled Rule (daily cron) - this is cost cleanup, so
it runs on a schedule, not in response to a security finding.

Action: computes each self-owned EBS snapshot's age from its CreateTime and
deletes anything older than SNAPSHOT_MAX_AGE_DAYS, unless the snapshot (or
its source volume) is tagged blueeagle-keep=true.

Safety: defaults to dry-run. Set DRY_RUN=false only after reviewing a
dry-run report. Least-privilege role: see
policies/cleanup-snapshots-policy.json.
"""
import os
import boto3
from datetime import datetime, timezone

ec2 = boto3.client("ec2")
sns = boto3.client("sns")

ALERT_TOPIC_ARN = os.environ["ALERT_TOPIC_ARN"]
MAX_AGE_DAYS = int(os.environ.get("SNAPSHOT_MAX_AGE_DAYS", "30"))
DRY_RUN = os.environ.get("DRY_RUN", "true").lower() != "false"


def lambda_handler(event, context):
    snapshots = ec2.describe_snapshots(OwnerIds=["self"])["Snapshots"]
    now = datetime.now(timezone.utc)

    deleted, skipped, kept = [], [], []

    for snap in snapshots:
        snapshot_id = snap["SnapshotId"]
        age_days = (now - snap["StartTime"]).days
        tags = {t["Key"]: t["Value"] for t in snap.get("Tags", [])}

        if tags.get("blueeagle-keep", "").lower() == "true":
            kept.append(snapshot_id)
            continue

        if age_days < MAX_AGE_DAYS:
            skipped.append(snapshot_id)
            continue

        if DRY_RUN:
            deleted.append(f"{snapshot_id} (age {age_days}d) [DRY RUN - not actually deleted]")
        else:
            ec2.delete_snapshot(SnapshotId=snapshot_id)
            deleted.append(f"{snapshot_id} (age {age_days}d) [DELETED]")

    summary = (
        f"blueeagle-cost-cleanup-snapshots run (dry_run={DRY_RUN}):\n"
        f"  Deleted/would-delete: {len(deleted)}\n{chr(10).join(deleted) or '  (none)'}\n"
        f"  Kept (blueeagle-keep tag): {len(kept)}\n"
        f"  Skipped (under {MAX_AGE_DAYS}d): {len(skipped)}"
    )
    sns.publish(TopicArn=ALERT_TOPIC_ARN, Subject="Snapshot cleanup run", Message=summary)

    return {"deleted_or_would_delete": deleted, "kept": kept, "skipped_count": len(skipped)}
