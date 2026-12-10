output "gateway_url" {
  value       = "https://${google_api_gateway_gateway.fleet.default_hostname}"
  description = "URL pública de API Gateway; requiere API key."
}

output "artifact_registry_repository" {
  value = "${var.region}-docker.pkg.dev/${var.project_id}/${var.artifact_repository}"
}

output "cloud_sql_connection_name" {
  value = google_sql_database_instance.fleet.connection_name
}

output "evidence_bucket" {
  value = google_storage_bucket.evidence.name
}

output "resend_secret_name" {
  value = google_secret_manager_secret.resend_api_key.secret_id
}

output "telemetry_topic" {
  value = google_pubsub_topic.telemetry.name
}

output "analytics_dataset" {
  value = google_bigquery_dataset.analytics.dataset_id
}

output "analytics_table" {
  value = google_bigquery_table.telemetry.table_id
}

output "firebase_hosting_default_url" {
  value       = "https://${var.project_id}.web.app"
  description = "URL esperada del sitio Firebase Hosting predeterminado."
}

output "alert_function_service_account" {
  value = google_service_account.alert_function.email
}

output "pubsub_push_service_account" {
  value = google_service_account.pubsub_push.email
}
