"""
blueeagle-cost-stop-nonprod

Trigger: EventBridge Scheduled Rule (e.g. weekdays 19:00 local time, plus
all day Saturday/Sunday).

Action: stops every EC2 instance and RDS instance tagged Environment=dev or
Environment=uat that's currently running. Never touches anything tagged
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
    ec2_targets = find_target_ec2_instances(desired_state="stopped")
    rds_targets = find_target_rds_instances(desired_status="stopped")

    if DRY_RUN:
        ec2_action, rds_action = "would stop", "would stop"
    else:
        if ec2_targets:
            ec2.stop_instances(InstanceIds=ec2_targets)
        for db_id in rds_targets:
            rds.stop_db_instance(DBInstanceIdentifier=db_id)
        ec2_action, rds_action = "stopped", "stopped"

    summary = (
        f"blueeagle-cost-stop-nonprod run (dry_run={DRY_RUN}):\n"
        f"  EC2 instances {ec2_action}: {ec2_targets}\n"
        f"  RDS instances {rds_action}: {rds_targets}\n"
        f"  Environment=prod resources: never considered, by design."
    )
    sns.publish(TopicArn=ALERT_TOPIC_ARN, Subject="Non-prod stop run", Message=summary)

    return {"ec2_instances": ec2_targets, "rds_instances": rds_targets, "dry_run": DRY_RUN}
