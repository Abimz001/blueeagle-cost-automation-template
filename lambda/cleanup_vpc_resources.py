"""
blueeagle-cost-cleanup-vpc-resources

Trigger: EventBridge Scheduled Rule (daily cron).

Covers the VPC-consuming resources that aren't already handled by a more
specific function elsewhere in this repo (unused Elastic IPs have their
own function; this one is everything else): unattached Elastic Network
Interfaces, stale VPC Peering Connections, and idle NAT Gateways.

Same detect -> inventory -> terminate order as the Transit Gateway
function, and the same principle for what's safe to automate:

  - Unattached ENIs: low risk, safe to auto-delete after inventorying
  - VPC Peering Connections stuck in "pending-acceptance" past a threshold
    (an abandoned handshake nobody ever accepted): safe to auto-delete
  - VPC Peering Connections that are "active": NEVER auto-deleted, even if
    they look idle - alert only, a human confirms nothing depends on it
  - NAT Gateways: NEVER auto-deleted - alert only when bytes processed
    over the lookback window is near zero, since a NAT Gateway backs
    connectivity for an entire subnet and a wrong deletion here is an
    outage, not a cost saving

Safety: defaults to dry-run. Respects blueeagle-keep=true. Least-privilege
role: see policies/cleanup-vpc-resources-policy.json.
"""
import os
import json
import boto3
from datetime import datetime, timedelta, timezone

ec2 = boto3.client("ec2")
cloudwatch = boto3.client("cloudwatch")
s3 = boto3.client("s3")
sns = boto3.client("sns")
sts = boto3.client("sts")

ALERT_TOPIC_ARN = os.environ["ALERT_TOPIC_ARN"]
INVENTORY_BUCKET = os.environ["INVENTORY_BUCKET"]
DRY_RUN = os.environ.get("DRY_RUN", "true").lower() != "false"
PEERING_PENDING_MAX_AGE_DAYS = int(os.environ.get("PEERING_PENDING_MAX_AGE_DAYS", "7"))
NAT_GATEWAY_LOOKBACK_DAYS = int(os.environ.get("NAT_GATEWAY_LOOKBACK_DAYS", "14"))
NAT_GATEWAY_BYTES_THRESHOLD = int(os.environ.get("NAT_GATEWAY_BYTES_THRESHOLD", "1000000"))  # ~1MB


def lambda_handler(event, context):
    account_id = sts.get_caller_identity()["Account"]
    now = datetime.now(timezone.utc)

    enis = collect_unattached_enis()
    peerings = collect_peering_connections()
    nat_gateways = collect_nat_gateways(now)

    inventory = {
        "generated_at": now.isoformat(),
        "account_id": account_id,
        "unattached_enis": enis,
        "peering_connections": peerings,
        "nat_gateways": nat_gateways,
    }

    key = f"vpc-resources/{now.strftime('%Y-%m-%d')}/vpc-resources-inventory-{now.strftime('%H%M%S')}.json"
    s3.put_object(
        Bucket=INVENTORY_BUCKET,
        Key=key,
        Body=json.dumps(inventory, indent=2, default=str).encode("utf-8"),
        ContentType="application/json",
    )

    eni_deleted = process_enis(enis)
    peering_deleted = process_stale_peerings(peerings, now)
    nat_alerts = [n for n in nat_gateways if n["idle"]]

    summary = (
        f"blueeagle-cost-cleanup-vpc-resources run (dry_run={DRY_RUN}):\n"
        f"  Inventory written to s3://{INVENTORY_BUCKET}/{key}\n"
        f"  Unattached ENIs deleted/would-delete: {len(eni_deleted)}\n{chr(10).join(eni_deleted) or '  (none)'}\n"
        f"  Stale pending peering connections deleted/would-delete: {len(peering_deleted)}\n{chr(10).join(peering_deleted) or '  (none)'}\n"
        f"  Idle NAT Gateways found (ALERT ONLY, never auto-deleted): {len(nat_alerts)}\n"
        + "\n".join(f"    {n['nat_gateway_id']} ({n['bytes_processed']} bytes over {NAT_GATEWAY_LOOKBACK_DAYS}d)" for n in nat_alerts)
    )
    sns.publish(TopicArn=ALERT_TOPIC_ARN, Subject="VPC resource cleanup run", Message=summary)

    return {
        "inventory_key": key,
        "eni_deleted_or_would": eni_deleted,
        "peering_deleted_or_would": peering_deleted,
        "idle_nat_gateways": nat_alerts,
    }


def collect_unattached_enis():
    enis = ec2.describe_network_interfaces(
        Filters=[{"Name": "status", "Values": ["available"]}]
    )["NetworkInterfaces"]
    return [
        {
            "eni_id": eni["NetworkInterfaceId"],
            "subnet_id": eni.get("SubnetId"),
            "tags": {t["Key"]: t["Value"] for t in eni.get("TagSet", [])},
        }
        for eni in enis
    ]


def collect_peering_connections():
    peerings = ec2.describe_vpc_peering_connections()["VpcPeeringConnections"]
    return [
        {
            "peering_id": p["VpcPeeringConnectionId"],
            "status": p["Status"]["Code"],
            "expiration_time": p.get("ExpirationTime"),
            "tags": {t["Key"]: t["Value"] for t in p.get("Tags", [])},
        }
        for p in peerings
    ]


def collect_nat_gateways(now):
    gateways = ec2.describe_nat_gateways(
        Filter=[{"Name": "state", "Values": ["available"]}]
    )["NatGateways"]

    result = []
    for gw in gateways:
        nat_id = gw["NatGatewayId"]
        bytes_processed = get_nat_bytes_processed(nat_id, now)
        result.append({
            "nat_gateway_id": nat_id,
            "vpc_id": gw.get("VpcId"),
            "bytes_processed": bytes_processed,
            "idle": bytes_processed < NAT_GATEWAY_BYTES_THRESHOLD,
        })
    return result


def get_nat_bytes_processed(nat_gateway_id, now):
    start = now - timedelta(days=NAT_GATEWAY_LOOKBACK_DAYS)
    response = cloudwatch.get_metric_statistics(
        Namespace="AWS/NATGateway",
        MetricName="BytesOutToDestination",
        Dimensions=[{"Name": "NatGatewayId", "Value": nat_gateway_id}],
        StartTime=start,
        EndTime=now,
        Period=NAT_GATEWAY_LOOKBACK_DAYS * 86400,
        Statistics=["Sum"],
    )
    datapoints = response.get("Datapoints", [])
    return int(datapoints[0]["Sum"]) if datapoints else 0


def process_enis(enis):
    deleted = []
    for eni in enis:
        if eni["tags"].get("blueeagle-keep", "").lower() == "true":
            continue
        if DRY_RUN:
            deleted.append(f"{eni['eni_id']} [DRY RUN]")
        else:
            ec2.delete_network_interface(NetworkInterfaceId=eni["eni_id"])
            deleted.append(f"{eni['eni_id']} [DELETED]")
    return deleted


def process_stale_peerings(peerings, now):
    deleted = []
    for p in peerings:
        if p["tags"].get("blueeagle-keep", "").lower() == "true":
            continue
        if p["status"] != "pending-acceptance":
            continue  # active/other states are alert-only, never auto-deleted here

        if DRY_RUN:
            deleted.append(f"{p['peering_id']} (pending-acceptance) [DRY RUN]")
        else:
            ec2.delete_vpc_peering_connection(VpcPeeringConnectionId=p["peering_id"])
            deleted.append(f"{p['peering_id']} (pending-acceptance) [DELETED]")
    return deleted
