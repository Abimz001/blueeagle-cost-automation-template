"""
blueeagle-cost-start-nonprod

Trigger: EventBridge Scheduled Rule (e.g. weekdays 07:00 local time).

Action: starts every EC2 instance and RDS instance tagged Environment=dev
or Environment=uat that's currently stopped. Never touches anything tagged
Environment=prod - see nonprod_schedule_helper.py for the hard-coded
exclusion this depends on.

Safety: defaults to dry-run. Least-privilege role: see
policies/stop-start-nonprod-policy.json.
"""
import os
import boto3
from nonprod_schedule_helper import find_target_ec2_instances, find_target_rds_instances

ec2 = boto3.client("ec2")
rds = boto3.client("rds")
sns = boto3.client("sns")

ALERT_TOPIC_ARN = os.environ["ALERT_TOPIC_ARN"]
DRY_RUN = os.environ.get("DRY_RUN", "true").lower() != "false"


def lambda_handler(event, context):
    ec2_targets = find_target_ec2_instances(desired_state="running")
    rds_targets = find_target_rds_instances(desired_status="available")

    if DRY_RUN:
        ec2_action, rds_action = "would start", "would start"
    else:
        if ec2_targets:
            ec2.start_instances(InstanceIds=ec2_targets)
        for db_id in rds_targets:
            rds.start_db_instance(DBInstanceIdentifier=db_id)
        ec2_action, rds_action = "started", "started"

    summary = (
        f"blueeagle-cost-start-nonprod run (dry_run={DRY_RUN}):\n"
        f"  EC2 instances {ec2_action}: {ec2_targets}\n"
        f"  RDS instances {rds_action}: {rds_targets}\n"
        f"  Environment=prod resources: never considered, by design."
    )
    sns.publish(TopicArn=ALERT_TOPIC_ARN, Subject="Non-prod start run", Message=summary)

    return {"ec2_instances": ec2_targets, "rds_instances": rds_targets, "dry_run": DRY_RUN}
