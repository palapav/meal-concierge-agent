terraform {
  required_version = ">= 1.5.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.0"
    }
  }
}

provider "google" {
  project = var.gcp_project_id
  region  = var.gcp_region
}

# Secret Manager for storing API keys securely
resource "google_secret_manager_secret" "api_key_secret" {
  secret_id = "meal-concierge-api-key"
  replication {
    user_managed {
      replicas {
        location = var.gcp_region
      }
    }
  }
}

# Cloud Run Service deployment for Meal Concierge Agent
resource "google_cloud_run_v2_service" "meal_concierge_service" {
  name     = "meal-concierge-agent"
  location = var.gcp_region
  ingress  = "INGRESS_TRAFFIC_ALL"

  template {
    containers {
      image = var.container_image
      env {
        name  = "ENVIRONMENT"
        value = "production"
      }
      env {
        name = "GEMINI_API_KEY"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.api_key_secret.secret_id
            version = "latest"
          }
        }
      }
      resources {
        limits = {
          cpu    = "1000m"
          memory = "512Mi"
        }
      }
    }
  }
}

resource "google_cloud_run_v2_service_iam_member" "public_access" {
  location = google_cloud_run_v2_service.meal_concierge_service.location
  name     = google_cloud_run_v2_service.meal_concierge_service.name
  role     = "roles/run.invoker"
  member   = "allUsers"
}
