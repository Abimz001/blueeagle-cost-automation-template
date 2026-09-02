#!/usr/bin/env python3
"""
collect_cost_inventory.py

Read-only inventory collector for Phase 1 of the cost sprint. This is the
script referenced in the brief as the thing that actually populates the
Cost Findings Register, rather than clicking through six different console
pages by hand and copying numbers into a spreadsheet.

It walks:
  - EBS snapshots (age, size, tags)
  - Unattached ("available") EBS volumes (age)
  - AMIs with no currently-running instance (age, backing snapshots)
  - Elastic IPs with no association
  - CloudWatch Log Groups with no retention policy set
  - EC2 instances, their state, and their Environment tag (to spot
    dev/uat instances that are running around the clock)
  - A best-effort sample of S3 object storage classes per bucket (a full
    picture needs S3 Storage Lens or the CUR - this is a lightweight
    approximation, not a replacement for either)

...then writes the whole thing as one timestamped JSON object to
blueeagle-cost-inventory-<account-id> in S3, under a dated key, so you can
re-run this weekly and actually see drift over time rather than only ever
having a single snapshot in time.

This script makes ZERO write/delete/modify calls against any inventoried
resource - the only write call in the entire file is the final S3 upload
of the report itself. Least-privilege role for this script: see
policies/cost-inventory-collector-policy.json.

Usage:
    python collect_cost_inventory.py \
        --bucket blueeagle-cost-inventory-123456789012 \
        --region eu-west-2
"""
import argparse
import json
import boto3
from datetime import datetime, timezone


def collect_snapshots(ec2):
    snapshots = ec2.describe_snapshots(OwnerIds=["self"])["Snapshots"]
    now = datetime.now(timezone.utc)
    return [
        {
            "snapshot_id": s["SnapshotId"],
            "volume_id": s.get("VolumeId"),
            "size_gb": s.get("VolumeSize"),
            "age_days": (now - s["StartTime"]).days,
            "tags": {t["Key"]: t["Value"] for t in s.get("Tags", [])},
        }
        for s in snapshots
    ]


def collect_unattached_volumes(ec2):
    volumes = ec2.describe_volumes(Filters=[{"Name": "status", "Values": ["available"]}])["Volumes"]
    now = datetime.now(timezone.utc)
    return [
        {
            "volume_id": v["VolumeId"],
            "size_gb": v["Size"],
            "volume_type": v["VolumeType"],
            "age_days": (now - v["CreateTime"]).days,
            "tags": {t["Key"]: t["Value"] for t in v.get("Tags", [])},
        }
        for v in volumes
    ]


def collect_gp2_volumes(ec2):
    """Separately flag gp2 volumes that are IN USE - these are a Phase 3
    gp3-migration candidate list, not a deletion candidate list."""
    volumes = ec2.describe_volumes(
        Filters=[{"Name": "volume-type", "Values": ["gp2"]}, {"Name": "status", "Values": ["in-use"]}]
    )["Volumes"]
    return [{"volume_id": v["VolumeId"], "size_gb": v["Size"]} for v in volumes]


def collect_amis(ec2):
    images = ec2.describe_images(Owners=["self"])["Images"]
    reservations = ec2.describe_instances(
        Filters=[{"Name": "instance-state-name", "Values": ["running", "stopped", "pending", "stopping"]}]
    )["Reservations"]
    in_use_image_ids = {i["ImageId"] for r in reservations for i in r["Instances"]}
    now = datetime.now(timezone.utc)

    result = []
    for image in images:
        creation_date = datetime.strptime(image["CreationDate"], "%Y-%m-%dT%H:%M:%S.%f%z")
        result.append({
            "image_id": image["ImageId"],
            "name": image.get("Name"),
            "age_days": (now - creation_date).days,
            "in_use": image["ImageId"] in in_use_image_ids,
            "backing_snapshots": [
                m["Ebs"]["SnapshotId"] for m in image.get("BlockDeviceMappings", []) if "Ebs" in m
            ],
            "tags": {t["Key"]: t["Value"] for t in image.get("Tags", [])},
        })
    return result


def collect_unused_eips(ec2):
    addresses = ec2.describe_addresses()["Addresses"]
    return [
        {
            "public_ip": a.get("PublicIp"),
            "allocation_id": a.get("AllocationId"),
            "tags": {t["Key"]: t["Value"] for t in a.get("Tags", [])},
        }
        for a in addresses
        if not (a.get("AssociationId") or a.get("InstanceId") or a.get("NetworkInterfaceId"))
    ]


def collect_log_group_retention(logs):
    never_expire = []
    paginator = logs.get_paginator("describe_log_groups")
    for page in paginator.paginate():
        for lg in page["logGroups"]:
            if "retentionInDays" not in lg:
                never_expire.append({
                    "log_group_name": lg["logGroupName"],
                    "stored_bytes": lg.get("storedBytes", 0),
                })
    return never_expire


def collect_instance_inventory(ec2):
    reservations = ec2.describe_instances()["Reservations"]
    result = []
    for reservation in reservations:
        for instance in reservation["Instances"]:
            tags = {t["Key"]: t["Value"] for t in instance.get("Tags", [])}
            result.append({
                "instance_id": instance["InstanceId"],
                "instance_type": instance["InstanceType"],
                "state": instance["State"]["Name"],
                "environment_tag": tags.get("Environment", "UNTAGGED"),
                "launch_time": instance["LaunchTime"].isoformat(),
            })
    return result


def collect_s3_storage_class_sample(s3, sample_size=200):
    """
    Lightweight approximation: samples up to `sample_size` objects per
    bucket and tallies storage classes seen. This is NOT a full accounting
    of storage - for that, use S3 Storage Lens or the Cost and Usage
    Report. This is here to give a quick directional signal per bucket
    during Phase 1, nothing more.
    """
    buckets = s3.list_buckets()["Buckets"]
    result = []
    for bucket in buckets:
        name = bucket["Name"]
        try:
            objects = s3.list_objects_v2(Bucket=name, MaxKeys=sample_size).get("Contents", [])
        except Exception as e:
            result.append({"bucket": name, "error": str(e)})
            continue

        tally = {}
        for obj in objects:
            storage_class = obj.get("StorageClass", "STANDARD")
            tally[storage_class] = tally.get(storage_class, 0) + 1

        result.append({"bucket": name, "sampled_objects": len(objects), "storage_class_sample": tally})
    return result


def main():
    parser = argparse.ArgumentParser(description="Collect a read-only cost inventory and upload it to S3.")
    parser.add_argument("--bucket", required=True, help="Destination S3 bucket, e.g. blueeagle-cost-inventory-<account-id>")
    parser.add_argument("--region", default="eu-west-2")
    args = parser.parse_args()

    session = boto3.Session(region_name=args.region)
    ec2 = session.client("ec2")
    logs = session.client("logs")
    s3 = session.client("s3")
    sts = session.client("sts")

    account_id = sts.get_caller_identity()["Account"]
    generated_at = datetime.now(timezone.utc)

    report = {
        "generated_at": generated_at.isoformat(),
        "account_id": account_id,
        "region": args.region,
        "snapshots": collect_snapshots(ec2),
        "unattached_volumes": collect_unattached_volumes(ec2),
        "gp2_volumes_in_use": collect_gp2_volumes(ec2),
        "amis": collect_amis(ec2),
        "unused_eips": collect_unused_eips(ec2),
        "log_groups_never_expire": collect_log_group_retention(logs),
        "instances": collect_instance_inventory(ec2),
        "s3_storage_class_sample": collect_s3_storage_class_sample(s3),
    }

    date_prefix = generated_at.strftime("%Y-%m-%d")
    key = f"inventory/{date_prefix}/cost-inventory.json"

    s3.put_object(
        Bucket=args.bucket,
        Key=key,
        Body=json.dumps(report, indent=2, default=str).encode("utf-8"),
        ContentType="application/json",
    )

    print(f"Uploaded inventory to s3://{args.bucket}/{key}")
    print(f"  Snapshots: {len(report['snapshots'])}")
    print(f"  Unattached volumes: {len(report['unattached_volumes'])}")
    print(f"  gp2 volumes (migration candidates): {len(report['gp2_volumes_in_use'])}")
    print(f"  AMIs: {len(report['amis'])} ({sum(1 for a in report['amis'] if not a['in_use'])} not in use)")
    print(f"  Unused EIPs: {len(report['unused_eips'])}")
    print(f"  Log groups with no retention set: {len(report['log_groups_never_expire'])}")
    print(f"  Instances: {len(report['instances'])}")


if __name__ == "__main__":
    main()
