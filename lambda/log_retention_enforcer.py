"""
blueeagle-cost-log-retention-enforcer

Trigger: EventBridge Scheduled Rule (daily cron).

Action: finds every CloudWatch Log Group with no retention policy set
(retentionInDays is absent, meaning "never expire") and applies the
account's default. This is a pure cost fix with essentially no risk - a
log group ages out old entries, it doesn't lose the ability to log new
ones - so this one is safe to run live from day one, unlike the deletion
functions above.

Least-privilege role: see policies/log-retention-enforcer-policy.json.
"""
import os
import boto3

logs = boto3.client("logs")
sns = boto3.client("sns")

ALERT_TOPIC_ARN = os.environ["ALERT_TOPIC_ARN"]
DEFAULT_RETENTION_DAYS = int(os.environ.get("DEFAULT_RETENTION_DAYS", "90"))


def lambda_handler(event, context):
    updated = []
    paginator = logs.get_paginator("describe_log_groups")

    for page in paginator.paginate():
        for log_group in page["logGroups"]:
            if "retentionInDays" in log_group:
                continue  # already has a retention policy, leave it alone

            name = log_group["logGroupName"]
            logs.put_retention_policy(logGroupName=name, retentionInDays=DEFAULT_RETENTION_DAYS)
            updated.append(name)

    summary = (
        f"blueeagle-cost-log-retention-enforcer run:\n"
        f"  Log groups updated to {DEFAULT_RETENTION_DAYS}-day retention: {len(updated)}\n"
        f"{chr(10).join(updated) or '  (none needed updating)'}"
    )
    sns.publish(TopicArn=ALERT_TOPIC_ARN, Subject="Log retention enforcement run", Message=summary)

    return {"updated_log_groups": updated}
