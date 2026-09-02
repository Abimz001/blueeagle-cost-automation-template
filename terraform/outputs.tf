output "dev_vpc_id" {
  value = aws_vpc.dev.id
}

output "uat_vpc_id" {
  value = aws_vpc.uat.id
}

output "prod_vpc_id" {
  value = aws_vpc.prod.id
}

output "dev_instance_id" {
  description = "blueeagle-dev-app-01 - always-on stop/start target"
  value       = aws_instance.dev_app.id
}

output "uat_instance_id" {
  description = "blueeagle-uat-app-01 - always-on stop/start target"
  value       = aws_instance.uat_app.id
}

output "prod_instance_id" {
  description = "blueeagle-prod-app-01 - must NEVER be touched by stop/start automation"
  value       = aws_instance.prod_app.id
}

output "dev_legacy_ami_id" {
  description = "blueeagle-dev-legacy-ami - the unused AMI cleanup target"
  value       = aws_ami_from_instance.dev_legacy.id
}

output "seeded_waste_summary" {
  description = "Quick checklist of what this baseline seeded, for Phase 1"
  value = {
    unattached_volumes = [aws_ebs_volume.dev_orphan.id, aws_ebs_volume.uat_orphan.id]
    old_snapshots       = [aws_ebs_snapshot.dev_old.id]
    unused_amis         = [aws_ami_from_instance.dev_legacy.id]
    unused_eips         = [aws_eip.dev_unused.public_ip, aws_eip.uat_unused.public_ip, aws_eip.prod_unused.public_ip]
    unattached_enis     = [aws_network_interface.dev_orphan.id]
    pending_peering     = [aws_vpc_peering_connection.dev_to_uat.id]
    no_retention_logs   = [aws_cloudwatch_log_group.dev_app.name, aws_cloudwatch_log_group.uat_app.name, aws_cloudwatch_log_group.prod_app.name]
    gp2_root_volume     = "blueeagle-dev-app-01 (see dev_instance_id above)"
  }
}
