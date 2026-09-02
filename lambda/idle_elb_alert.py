"""
blueeagle-cost-idle-elb-alert

Trigger: EventBridge Scheduled Rule (weekly cron).

Action: identifies load balancers with zero healthy targets, or negligible
request volume over the lookback window, and alerts. Deliberately does NOT
delete anything - removing a load balancer is a bigger blast-radius
decision than the rest of this repo's cleanup functions (DNS, client
configuration, and other infrastructure may still reference it even if
traffic looks idle), so a human reviews and decides here.

Least-privilege role: see policies/idle-elb-alert-policy.json.
"""
import os
import boto3
from datetime import datetime, timedelta, timezone

elbv2 = boto3.client("elbv2")
cloudwatch = boto3.client("cloudwatch")
sns = boto3.client("sns")

ALERT_TOPIC_ARN = os.environ["ALERT_TOPIC_ARN"]
LOOKBACK_DAYS = int(os.environ.get("LOOKBACK_DAYS", "14"))
REQUEST_THRESHOLD = int(os.environ.get("REQUEST_THRESHOLD", "10"))


def lambda_handler(event, context):
    load_balancers = elbv2.describe_load_balancers()["LoadBalancers"]
    idle_candidates = []

    for lb in load_balancers:
        lb_arn = lb["LoadBalancerArn"]
        lb_name = lb["LoadBalancerName"]

        target_groups = elbv2.describe_target_groups(LoadBalancerArn=lb_arn)["TargetGroups"]
        healthy_target_count = count_healthy_targets(target_groups)
        request_count = get_request_count(lb)

        if healthy_target_count == 0 or request_count < REQUEST_THRESHOLD:
            idle_candidates.append(
                f"{lb_name}: {healthy_target_count} healthy targets, "
                f"{request_count} requests over last {LOOKBACK_DAYS}d"
            )

    if idle_candidates:
        message = (
            f"blueeagle-cost-idle-elb-alert found {len(idle_candidates)} candidate(s) for review "
            f"(NOT auto-deleted - review and decide manually):\n" + "\n".join(idle_candidates)
        )
        sns.publish(TopicArn=ALERT_TOPIC_ARN, Subject="Idle load balancer(s) found", Message=message)

    return {"idle_candidates": idle_candidates}


def count_healthy_targets(target_groups):
    total_healthy = 0
    for tg in target_groups:
        health = elbv2.describe_target_health(TargetGroupArn=tg["TargetGroupArn"])["TargetHealthDescriptions"]
        total_healthy += sum(1 for t in health if t["TargetHealth"]["State"] == "healthy")
    return total_healthy


def get_request_count(lb):
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=LOOKBACK_DAYS)
    dimension_name = "LoadBalancer"
    dimension_value = "/".join(lb["LoadBalancerArn"].split("/")[-3:])

    response = cloudwatch.get_metric_statistics(
        Namespace="AWS/ApplicationELB",
        MetricName="RequestCount",
        Dimensions=[{"Name": dimension_name, "Value": dimension_value}],
        StartTime=start,
        EndTime=end,
        Period=LOOKBACK_DAYS * 86400,
        Statistics=["Sum"],
    )
    datapoints = response.get("Datapoints", [])
    return int(datapoints[0]["Sum"]) if datapoints else 0
