output "public_ip" {
  description = "Elastic IPv4 address of the BharatLaw AI server."
  value       = aws_eip.bharatlaw.public_ip
}

output "base_url" {
  description = "Base URL of the deployed BharatLaw AI site."
  value       = var.public_domain != "" ? "https://${trimprefix(var.public_domain, "https://")}" : "http://${aws_eip.bharatlaw.public_ip}"
}

output "website_url" {
  value = "${var.public_domain != "" ? "https://${trimprefix(var.public_domain, "https://")}" : "http://${aws_eip.bharatlaw.public_ip}"}/website"
}

output "offline_hub_url" {
  value = "${var.public_domain != "" ? "https://${trimprefix(var.public_domain, "https://")}" : "http://${aws_eip.bharatlaw.public_ip}"}/offline"
}

output "assistant_url" {
  value = "${var.public_domain != "" ? "https://${trimprefix(var.public_domain, "https://")}" : "http://${aws_eip.bharatlaw.public_ip}"}/assistant"
}

output "health_url" {
  value = "${var.public_domain != "" ? "https://${trimprefix(var.public_domain, "https://")}" : "http://${aws_eip.bharatlaw.public_ip}"}/api/v1/health"
}

output "instance_id" {
  value = aws_instance.bharatlaw.id
}
