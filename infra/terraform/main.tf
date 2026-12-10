terraform {
  required_version = ">= 1.6.0"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.30"
    }
    google-beta = {
      source  = "hashicorp/google-beta"
      version = "~> 6.30"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

provider "google-beta" {
  project = var.project_id
  region  = var.region
}

locals {
  required_apis = toset([
    "apigateway.googleapis.com",
    "artifactregistry.googleapis.com",
    "bigquery.googleapis.com",
    "bigquerydatatransfer.googleapis.com",
    "cloudbuild.googleapis.com",
    "cloudfunctions.googleapis.com",
    "cloudresourcemanager.googleapis.com",
    "firebase.googleapis.com",
    "firebasehosting.googleapis.com",
    "firestore.googleapis.com",
    "iam.googleapis.com",
    "iamcredentials.googleapis.com",
    "logging.googleapis.com",
    "monitoring.googleapis.com",
    "pubsub.googleapis.com",
    "run.googleapis.com",
    "secretmanager.googleapis.com",
    "servicecontrol.googleapis.com",
    "servicemanagement.googleapis.com",
    "sqladmin.googleapis.com",
    "storage.googleapis.com",
  ])
  service_name = "fleetmonitor-api"
}

resource "google_project_service" "apis" {
  for_each           = local.required_apis
  project            = var.project_id
  service            = each.value
  disable_on_destroy = false
}

resource "google_artifact_registry_repository" "app" {
  depends_on    = [google_project_service.apis]
  location      = var.region
  repository_id = var.artifact_repository
  description   = "Imágenes de FleetMonitor"
  format        = "DOCKER"
}

resource "google_service_account" "api" {
  account_id   = "fleetmonitor-api"
  display_name = "FleetMonitor Cloud Run API"
}

resource "google_service_account" "gateway" {
  account_id   = "fleetmonitor-gateway"
  display_name = "FleetMonitor API Gateway backend identity"
}

resource "google_service_account" "alert_function" {
  account_id   = "fleetmonitor-alerts"
  display_name = "FleetMonitor speed alert function"
}

resource "google_service_account" "pubsub_push" {
  account_id   = "fleetmonitor-pubsub"
  display_name = "FleetMonitor Pub/Sub push identity"
}

resource "google_project_iam_member" "api_roles" {
  for_each = toset([
    "roles/cloudsql.client",
    "roles/cloudsql.instanceUser",
    "roles/datastore.user",
  ])
  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.api.email}"
}

resource "google_pubsub_topic_iam_member" "api_can_publish" {
  project = var.project_id
  topic   = google_pubsub_topic.telemetry.name
  role    = "roles/pubsub.publisher"
  member  = "serviceAccount:${google_service_account.api.email}"
}

resource "google_service_account_iam_member" "api_can_sign_urls" {
  service_account_id = google_service_account.api.name
  role               = "roles/iam.serviceAccountTokenCreator"
  member             = "serviceAccount:${google_service_account.api.email}"
}

resource "google_project_service_identity" "pubsub" {
  provider   = google-beta
  project    = var.project_id
  service    = "pubsub.googleapis.com"
  depends_on = [google_project_service.apis]
}

resource "google_secret_manager_secret_iam_member" "alerts_can_read_resend_key" {
  project   = var.project_id
  secret_id = google_secret_manager_secret.resend_api_key.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.alert_function.email}"
}

resource "google_service_account_iam_member" "pubsub_can_mint_token" {
  service_account_id = google_service_account.pubsub_push.name
  role               = "roles/iam.serviceAccountTokenCreator"
  member             = "serviceAccount:${google_project_service_identity.pubsub.email}"
}

resource "google_sql_database_instance" "fleet" {
  name                = "fleetmonitor-db"
  region              = var.region
  database_version    = "POSTGRES_16"
  deletion_protection = true
  depends_on          = [google_project_service.apis]

  settings {
    tier              = var.db_tier
    availability_type = var.db_availability_type
    disk_autoresize   = true
    disk_size         = 10
    backup_configuration {
      enabled                        = true
      point_in_time_recovery_enabled = true
      transaction_log_retention_days = 7
      backup_retention_settings {
        retained_backups = 7
      }
    }
    ip_configuration {
      ipv4_enabled = true
      ssl_mode     = "ENCRYPTED_ONLY"
    }
    database_flags {
      name  = "cloudsql.iam_authentication"
      value = "on"
    }
  }
}

resource "google_sql_database" "fleet" {
  name     = "fleetmonitor"
  instance = google_sql_database_instance.fleet.name
}

resource "google_sql_user" "api" {
  name     = trimsuffix(google_service_account.api.email, ".gserviceaccount.com")
  instance = google_sql_database_instance.fleet.name
  type     = "CLOUD_IAM_SERVICE_ACCOUNT"
}

resource "google_firestore_database" "fleet" {
  project                     = var.project_id
  name                        = "(default)"
  location_id                 = var.firestore_location
  type                        = "FIRESTORE_NATIVE"
  app_engine_integration_mode = "DISABLED"
  deletion_policy             = "ABANDON"
  depends_on                  = [google_project_service.apis]
}

resource "google_pubsub_topic" "telemetry" {
  name       = "fleetmonitor-telemetry-events"
  depends_on = [google_project_service.apis]
}

resource "google_pubsub_topic" "alerts_dead_letter" {
  name       = "fleetmonitor-alerts-dead-letter"
  depends_on = [google_project_service.apis]
}

resource "google_bigquery_dataset" "analytics" {
  dataset_id                 = "fleetmonitor_analytics"
  location                   = var.bigquery_location
  delete_contents_on_destroy = false
  description                = "Telemetría, anomalías y resultados FleetMonitor"
  depends_on                 = [google_project_service.apis]
}

resource "google_bigquery_table" "telemetry" {
  dataset_id          = google_bigquery_dataset.analytics.dataset_id
  table_id            = "telemetria"
  deletion_protection = true
  description         = "Histórico de eventos de telemetría"
  time_partitioning {
    type  = "DAY"
    field = "marca_tiempo"
  }
  clustering = ["vehiculo_id"]
  schema = jsonencode([
    { name = "event_id", type = "STRING", mode = "REQUIRED" },
    { name = "vehiculo_id", type = "STRING", mode = "REQUIRED" },
    { name = "marca_tiempo", type = "TIMESTAMP", mode = "REQUIRED" },
    { name = "latitud", type = "FLOAT", mode = "REQUIRED" },
    { name = "longitud", type = "FLOAT", mode = "REQUIRED" },
    { name = "velocidad_kmh", type = "FLOAT", mode = "REQUIRED" },
    { name = "exceso_velocidad", type = "BOOLEAN", mode = "REQUIRED" },
  ])
}

resource "google_bigquery_table" "ground_truth" {
  dataset_id          = google_bigquery_dataset.analytics.dataset_id
  table_id            = "ground_truth"
  deletion_protection = false
  description         = "Etiquetas del simulador, cargadas por minuto"
  time_partitioning {
    type  = "DAY"
    field = "minuto"
  }
  clustering = ["vehiculo_id"]
  schema = jsonencode([
    { name = "vehiculo_id", type = "STRING", mode = "REQUIRED" },
    { name = "minuto", type = "TIMESTAMP", mode = "REQUIRED" },
    { name = "is_anomaly", type = "BOOLEAN", mode = "REQUIRED" },
    { name = "anomaly_types", type = "STRING", mode = "NULLABLE" },
  ])
}

resource "google_bigquery_dataset_iam_member" "pubsub_can_write_analytics" {
  project    = var.project_id
  dataset_id = google_bigquery_dataset.analytics.dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${google_project_service_identity.pubsub.email}"
}

resource "google_storage_bucket" "evidence" {
  name                        = "${var.project_id}-fleetmonitor-evidence"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false
  versioning {
    enabled = true
  }
  cors {
    origin          = var.allowed_upload_origins
    method          = ["POST"]
    response_header = ["Content-Type", "x-goog-resumable"]
    max_age_seconds = 3600
  }
}

resource "google_storage_bucket_iam_member" "api_uploads" {
  bucket = google_storage_bucket.evidence.name
  role   = "roles/storage.objectCreator"
  member = "serviceAccount:${google_service_account.api.email}"
}

resource "google_secret_manager_secret" "resend_api_key" {
  secret_id = "fleetmonitor-resend-api-key"
  replication {
    auto {}
  }
  depends_on = [google_project_service.apis]
}

resource "google_secret_manager_secret" "db_admin_password" {
  secret_id = "fleetmonitor-db-admin-password"
  replication {
    auto {}
  }
  depends_on = [google_project_service.apis]
}

resource "google_cloud_run_v2_service" "api" {
  name                = local.service_name
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_ALL"
  deletion_protection = false
  depends_on          = [google_project_service.apis]

  template {
    service_account                  = google_service_account.api.email
    max_instance_request_concurrency = 80
    timeout                          = "30s"
    scaling {
      min_instance_count = 0
      max_instance_count = var.max_run_instances
    }
    containers {
      image = "${var.region}-docker.pkg.dev/${var.project_id}/${var.artifact_repository}/fleetmonitor:${var.image_tag}"
      ports {
        container_port = 8080
      }
      resources {
        limits = {
          cpu    = "1"
          memory = "512Mi"
        }
        cpu_idle = true
      }
      env {
        name  = "GOOGLE_CLOUD_PROJECT"
        value = var.project_id
      }
      env {
        name  = "DB_INSTANCE_CONNECTION_NAME"
        value = google_sql_database_instance.fleet.connection_name
      }
      env {
        name  = "DB_IAM_USER"
        value = google_sql_user.api.name
      }
      env {
        name  = "DB_NAME"
        value = google_sql_database.fleet.name
      }
      env {
        name  = "UPLOAD_BUCKET"
        value = google_storage_bucket.evidence.name
      }
      env {
        name  = "TELEMETRY_TOPIC"
        value = google_pubsub_topic.telemetry.name
      }
      env {
        name  = "SPEED_LIMIT_KPH"
        value = tostring(var.speed_limit_kph)
      }
      env {
        name  = "UPLOAD_ALLOWED_ORIGINS"
        value = join(",", var.allowed_web_origins)
      }
      startup_probe {
        initial_delay_seconds = 0
        timeout_seconds       = 2
        period_seconds        = 5
        failure_threshold     = 6
        http_get {
          path = "/healthz"
          port = 8080
        }
      }
    }
  }
}

resource "google_cloud_run_v2_service_iam_member" "gateway_invoker" {
  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_service.api.name
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.gateway.email}"
}

resource "google_pubsub_topic_iam_member" "dead_letter_publisher" {
  project = var.project_id
  topic   = google_pubsub_topic.alerts_dead_letter.name
  role    = "roles/pubsub.publisher"
  member  = "serviceAccount:${google_project_service_identity.pubsub.email}"
}

resource "google_pubsub_subscription" "alerts_dead_letter" {
  name  = "fleetmonitor-alerts-dead-letter-sub"
  topic = google_pubsub_topic.alerts_dead_letter.id
}

resource "google_pubsub_subscription" "alerts_push" {
  count = var.alert_function_url == "" ? 0 : 1

  name                 = "fleetmonitor-alerts-push"
  topic                = google_pubsub_topic.telemetry.id
  filter               = "attributes.speeding = \"true\""
  ack_deadline_seconds = 30

  push_config {
    push_endpoint = var.alert_function_url
    oidc_token {
      service_account_email = google_service_account.pubsub_push.email
      audience              = var.alert_function_url
    }
  }
  dead_letter_policy {
    dead_letter_topic     = google_pubsub_topic.alerts_dead_letter.id
    max_delivery_attempts = 10
  }
  retry_policy {
    minimum_backoff = "10s"
    maximum_backoff = "600s"
  }
  depends_on = [
    google_cloud_run_v2_service_iam_member.alert_function_invoker,
    google_pubsub_topic_iam_member.dead_letter_publisher,
    google_service_account_iam_member.pubsub_can_mint_token,
  ]
}

resource "google_cloud_run_v2_service_iam_member" "alert_function_invoker" {
  count = var.alert_function_url == "" ? 0 : 1

  project  = var.project_id
  location = var.region
  name     = "fleetmonitor-alert-email"
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.pubsub_push.email}"
}

resource "google_pubsub_subscription" "analytics" {
  name  = "fleetmonitor-analytics"
  topic = google_pubsub_topic.telemetry.id

  bigquery_config {
    table               = "${var.project_id}.${google_bigquery_dataset.analytics.dataset_id}.${google_bigquery_table.telemetry.table_id}"
    use_table_schema    = true
    drop_unknown_fields = false
  }

  depends_on = [
    google_bigquery_dataset_iam_member.pubsub_can_write_analytics,
  ]
}

resource "google_api_gateway_api" "fleet" {
  provider   = google-beta
  api_id     = "fleetmonitor-api"
  depends_on = [google_project_service.apis]
}

resource "google_api_gateway_api_config" "fleet" {
  provider      = google-beta
  api           = google_api_gateway_api.fleet.api_id
  api_config_id = "fleetmonitor-${replace(var.image_tag, ".", "-")}"
  display_name  = "FleetMonitor ${var.image_tag}"
  gateway_config {
    backend_config {
      google_service_account = google_service_account.gateway.email
    }
  }
  openapi_documents {
    document {
      path = "fleetmonitor-openapi.yaml"
      contents = base64encode(templatefile("${path.module}/gateway.yaml.tftpl", {
        backend_url = google_cloud_run_v2_service.api.uri
      }))
    }
  }
  lifecycle {
    create_before_destroy = true
  }
  depends_on = [google_cloud_run_v2_service_iam_member.gateway_invoker]
}

resource "google_api_gateway_gateway" "fleet" {
  provider   = google-beta
  gateway_id = "fleetmonitor"
  region     = var.region
  api_config = google_api_gateway_api_config.fleet.id
}
