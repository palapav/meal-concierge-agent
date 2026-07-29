output "service_url" {
  value       = google_cloud_run_v2_service.meal_concierge_service.uri
  description = "The public URL of the deployed Cloud Run agent service"
}

output "secret_id" {
  value       = google_secret_manager_secret.api_key_secret.secret_id
  description = "The secret ID for the API key in Secret Manager"
}
