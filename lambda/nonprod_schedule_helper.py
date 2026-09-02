"""
Shared helper for blueeagle-cost-stop-nonprod and blueeagle-cost-start-nonprod.

The one rule that matters more than any other in this whole repo: these
functions NEVER act on anything tagged Environment=prod. That check is not
an environment variable and not something a caller can override at
invocation time - it's a hard-coded exclusion in find_target_instances()
below, on purpose.
"""
import boto3

ec2 = boto3.client("ec2")
rds = boto3.client("rds")

NONPROD_ENVIRONMENTS = {"dev", "uat"}  # deliberately does NOT include "prod"


def find_target_ec2_instances(desired_state):
    """
    desired_state: "running" (for start) or "stopped" (for stop).
    Returns instance IDs tagged Environment=dev or Environment=uat that are
    NOT already in the desired state. Never returns anything tagged
    Environment=prod, regardless of what else is passed in.
    """
    reservations = ec2.describe_instances(
        Filters=[{"Name": "tag:Environment", "Values": list(NONPROD_ENVIRONMENTS)}]
    )["Reservations"]

    target_ids = []
    for reservation in reservations:
        for instance in reservation["Instances"]:
            tags = {t["Key"]: t["Value"] for t in instance.get("Tags", [])}

            # Defence in depth: even though the filter above already excludes
            # anything not tagged dev/uat, re-check explicitly rather than
            # trusting the filter alone.
            if tags.get("Environment") == "prod":
                continue

            current_state = instance["State"]["Name"]
            other_state = "stopped" if desired_state == "running" else "running"
            if current_state == other_state:
                target_ids.append(instance["InstanceId"])

    return target_ids


def find_target_rds_instances(desired_status):
    instances = rds.describe_db_instances()["DBInstances"]
    target_ids = []

    for db in instances:
        arn = db["DBInstanceArn"]
        tags = {t["Key"]: t["Value"] for t in rds.list_tags_for_resource(ResourceName=arn)["TagList"]}

        if tags.get("Environment") == "prod" or tags.get("Environment") not in NONPROD_ENVIRONMENTS:
            continue

        other_status = "stopped" if desired_status == "available" else "available"
        if db["DBInstanceStatus"] == other_status:
            target_ids.append(db["DBInstanceIdentifier"])

    return target_ids
