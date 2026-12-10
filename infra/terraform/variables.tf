variable "project_id" {
  description = "ID de un proyecto de Google Cloud ya creado y con facturación activa."
  type        = string
}

variable "region" {
  description = "Región principal de los servicios."
  type        = string
  default     = "us-central1"
}

variable "firestore_location" {
  description = "Ubicación de Firestore; debe ser compatible con la región de Cloud Run."
  type        = string
  default     = "nam5"
}

variable "bigquery_location" {
  description = "Ubicación del dataset analítico."
  type        = string
  default     = "US"
}

variable "speed_limit_kph" {
  description = "Umbral de velocidad que activa la alerta."
  type        = number
  default     = 80
  validation {
    condition     = var.speed_limit_kph > 0
    error_message = "speed_limit_kph debe ser positivo."
  }
}

variable "alert_function_url" {
  description = "URL HTTP de Cloud Function tras desplegarla; habilita la suscripción push autenticada."
  type        = string
  default     = ""
}

variable "artifact_repository" {
  type    = string
  default = "fleetmonitor"
}

variable "image_tag" {
  description = "Etiqueta inmutable, preferiblemente un SHA de Git."
  type        = string
  default     = "v1"
}

variable "db_tier" {
  description = "Tier de Cloud SQL. Usar un tier mayor para producción."
  type        = string
  default     = "db-f1-micro"
}

variable "db_availability_type" {
  description = "ZONAL para pruebas; REGIONAL habilita alta disponibilidad."
  type        = string
  default     = "ZONAL"
  validation {
    condition     = contains(["ZONAL", "REGIONAL"], var.db_availability_type)
    error_message = "db_availability_type debe ser ZONAL o REGIONAL."
  }
}

variable "allowed_upload_origins" {
  description = "Orígenes web autorizados para cargas directas a Storage."
  type        = list(string)
  default     = ["http://localhost:5173"]
}

variable "allowed_web_origins" {
  description = "Orígenes de la PWA autorizados para llamadas al API."
  type        = list(string)
  default     = []
}

variable "alert_email_from" {
  type    = string
  default = "FleetMonitor <alerts@example.com>"
}

variable "alert_email_to" {
  type    = string
  default = "operations@example.com"
}

variable "max_run_instances" {
  type    = number
  default = 10
}
