variable "aws_region" {
  description = "AWS region (ap-south-1 = Mumbai for lowest latency in India)."
  type        = string
  default     = "ap-south-1"
}

variable "project_name" {
  description = "Tag/name prefix for created AWS resources."
  type        = string
  default     = "bharatlaw-ai"
}

variable "instance_type" {
  description = "EC2 instance type. t3.small (2 GiB RAM + 2 GB swap) minimum; t3.medium (4 GiB) recommended."
  type        = string
  default     = "t3.small"
}

variable "root_volume_gb" {
  description = "gp3 root EBS volume size in GiB."
  type        = number
  default     = 25
}

variable "ssh_allowed_cidr" {
  description = "CIDR allowed for SSH (port 22). Restrict to your IP (e.g. 1.2.3.4/32) or leave empty to disable SSH port 22 and use EC2 Instance Connect."
  type        = string
  default     = ""
}

variable "repo_url" {
  description = "Git repository URL cloned on the EC2 host."
  type        = string
  default     = "https://github.com/mukundkhandelwal463/Law_AI.git"
}

variable "repo_branch" {
  description = "Git branch to deploy."
  type        = string
  default     = "main"
}

variable "database_url" {
  description = "ROTATED Neon (or external PostgreSQL 16) connection URL. NEVER commit terraform.tfvars!"
  type        = string
  sensitive   = true

  validation {
    condition     = can(regex("^postgres(ql)?://", var.database_url))
    error_message = "database_url must start with postgresql:// or postgres://."
  }
}

variable "public_domain" {
  description = "Optional HTTPS domain pointing to this EC2 EIP (leave empty to serve plain HTTP on the public IP)."
  type        = string
  default     = ""
}

variable "llm_base_url" {
  description = "Optional self-hosted GPU Ollama/vLLM URL. Leave empty to run verified-RAG Online Mode."
  type        = string
  default     = ""
}

variable "llm_model" {
  description = "Model tag used when llm_base_url is set."
  type        = string
  default     = "bharatlaw-legal-v3"
}

variable "key_pair_name" {
  description = "Optional existing EC2 key pair name for SSH (leave empty to use EC2 Instance Connect / SSM)."
  type        = string
  default     = ""
}

variable "model_v1_url" {
  description = "Optional public download URL for bharatlaw-q4_k_m.gguf (v1)."
  type        = string
  default     = ""
}

variable "model_v2_url" {
  description = "Optional public download URL for bharatlaw-v2-q4_k_m.gguf (v2)."
  type        = string
  default     = ""
}

variable "model_v3_url" {
  description = "Optional public download URL for bharatlaw-v3-3b-q4_k_m.gguf (v3)."
  type        = string
  default     = ""
}
