variable "gcp_project_id" {
  type        = string
  description = "GCP Project ID"
  default     = "meal-concierge-dev"
}

variable "gcp_region" {
  type        = string
  description = "GCP Region for deployment"
  default     = "us-central1"
}

variable "container_image" {
  type        = string
  description = "Docker container image path"
  default     = "gcr.io/meal-concierge-dev/agent:latest"
}
