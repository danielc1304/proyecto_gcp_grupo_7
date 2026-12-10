# FleetMonitor — arquitectura v2

Implementación de la **versión 2** de `FleetMonitor_Documento_Arquitectura_v2.docx`.
La solución ahora incluye PWA React para mapa/evidencias, dos consumidores
independientes de Pub/Sub (alertas y BigQuery), BigQuery ML y la guía para
publicar un tablero en Looker Studio.

## Componentes entregados

| Capa | Implementación |
|---|---|
| PWA | React + TypeScript + Vite + Leaflet, manifiesto instalable, mapa que consulta posiciones cada 5 s y carga de fotos directa a Storage. |
| Entrada/API | API Gateway con API key, Cloud Run/FastAPI y endpoints de inventario, telemetría y configuración. |
| Operación | Firestore para historial y última posición; PostgreSQL/Cloud SQL y Alembic para vehículos, choferes y asignaciones sin duplicados activos. |
| Evidencias | Política POST firmada V4, con expiración de 15 minutos, MIME permitido y tamaño máximo 5 MiB. El binario no pasa por la API. |
| Eventos | Cloud Run publica **cada** evento en Pub/Sub. Una suscripción BigQuery persiste telemetría; otra push autenticada filtrada por exceso de velocidad invoca la Cloud Function, con reintentos y dead-letter. |
| Analítica | BigQuery particionado/agrupado, vista por minuto, ARIMA_PLUS y SQL complementario para saltos GPS/detenciones; scripts de evaluación y guía de Looker Studio. |
| Entrega | Terraform, Cloud Build para pruebas/build de API, configuración separada para compilar/publicar Firebase Hosting, Secret Manager. |

### Contratos principales

- `POST /v1/telemetry`: `event_id`, `vehicle_id`, `latitude`, `longitude`,
  `speed_kph`, `recorded_at` opcional. Publica el evento analítico con los
  campos `event_id`, `vehiculo_id`, `marca_tiempo`, `latitud`, `longitud`,
  `velocidad_kmh` y `exceso_velocidad`.
- `GET /v1/positions` y `GET /v1/vehicles/{id}/position`: últimas posiciones
  usadas por el mapa.
- `GET /v1/config`: publica el umbral vigente para que la PWA marque excesos
  usando la misma configuración del backend.
- `POST /v1/vehicles`, `/v1/drivers`, `/v1/assignments` y
  `/v1/assignments/{id}/close`: inventario y asignaciones ACID.
- `POST /v1/evidence/upload-policy`: prepara una carga directa a Cloud Storage.
- La alerta se activa si `speed_kph > SPEED_LIMIT_KPH` (80 km/h por defecto);
  la Function ignora mensajes que no superen ese umbral.

## Árbol del proyecto

```text
app/                         FastAPI, Firestore, Pub/Sub, Cloud SQL
alembic/                     Migraciones del inventario PostgreSQL
functions/alert_email/       Cloud Function HTTP para alertas de Pub/Sub
web/                         PWA React, mapa Leaflet y carga de evidencias
analytics/                   SQL BigQuery ML, vistas, evaluación y tablero
infra/terraform/             Servicios, permisos, datos e infraestructura
scripts/simulate_fleet.py    Simulador 50 vehículos y etiquetas de anomalías
cloudbuild.yaml              Pruebas y publicación de imagen del backend
cloudbuild-web.yaml          Build y despliegue de Firebase Hosting
```

## Arquitectura

```text
Simulador / PWA
       |
API Gateway (API key, cuota, HTTPS)
       |
Cloud Run / FastAPI
  |         |             |             |
Firestore  Cloud SQL   Cloud Storage   Pub/Sub (todos los eventos)
posición   inventario  carga directa     |             |
                                      Cloud Function   BigQuery
                                      email Resend      | particionado
                                                   vista 1 minuto
                                                     |         |
                                                 BigQuery ML  Looker Studio
```

## Límites, seguridad y operación

- El documento v2 declara datos simulados, una sola región, sin integración GPS
  real, sin aplicación móvil nativa y sin multi-región. La PWA es la aplicación
  web del alcance; **no** incluye login/roles de usuario porque la v2 no define
  identidad ni perfiles de acceso. Antes de abrirla a una flota real, incorporar
  identidad de usuario/dispositivo (por ejemplo, Identity Platform/OIDC) y
  autorización por vehículo.
- La API key embebida en el JavaScript de una PWA es visible para sus usuarios;
  no es un secreto ni una autenticación por persona. Restríngela al API Gateway,
  limita cuotas y, cuando sea compatible con tus clientes, limita también por
  origen web/referer. No uses esa key como único control de datos sensibles.
- Cloud Run sigue sin invocación pública anónima: API Gateway y la suscripción
  Pub/Sub usan identidades IAM. API CORS y Storage CORS se delimitan a los
  orígenes permitidos en Terraform.
- Las credenciales de Resend y la contraseña administrativa de PostgreSQL se
  guardan en Secret Manager. La aplicación usa autenticación IAM a Cloud SQL,
  no un password estático. La key pública de Gateway se configura en el build
  web, pero debe considerarse información pública.
- Pub/Sub entrega al menos una vez. Resend recibe `event_id` como clave de
  idempotencia; monitorea también la dead-letter y define su proceso de replay.
- No se afirma que la latencia p95 <300 ms, el arranque en frío <5 s, errores
  5xx <1 %, disponibilidad 99,5 %, lectura <200 ms, correo <30 s, retraso BQ
  <1 min, recall ≥80 % o precisión ≥70 % ya se hayan medido. Son metas para
  comprobar después del despliegue. El modelo no garantiza esos resultados en
  datos simulados ni con una flota real.
- `db-f1-micro` y Cloud SQL zonal se ofrecen para pruebas económicas; no son
  recomendación de producción. Para producción, dimensiona la instancia, usa
  alta disponibilidad regional, red privada y restauraciones ensayadas.
- 50 vehículos a una lectura cada 5 s producen 10 solicitudes/s, ~864.000/día
  y ~26 millones/mes continuos. API Gateway cobra por llamada; BigQuery,
  Firestore, SQL, Pub/Sub, Hosting, Storage, Cloud Build y Resend también pueden
  tener costos/cuotas. Define presupuesto y límites antes de generar tráfico.
- Looker Studio y Firebase Hosting requieren aceptación/activación de sus
  servicios en el proyecto/cuentas. La PWA usa tiles comunitarios de
  OpenStreetMap para demostración; adopta un proveedor de mapas adecuado antes
  de uso comercial o tráfico alto.

## Requisitos

1. Proyecto de Google Cloud con billing activo y permisos para APIs, IAM, Cloud
   Run, Cloud Functions gen2, API Gateway, Firestore, Cloud SQL, Pub/Sub,
   BigQuery, Storage, Secret Manager, Cloud Build y Firebase Hosting.
2. `gcloud`, Terraform >= 1.6, Python 3.12, Node.js 22/npm, Firebase CLI o
   `npx firebase-tools`. Docker solo es necesario para builds locales.
3. Cuenta [Resend](https://resend.com/) con dominio de remitente verificado y
   dirección receptora de operaciones.
4. Una cuenta Google para Looker Studio y una API key dedicada a Gateway.

Inicia sesión:

```powershell
gcloud auth login
gcloud auth application-default login
gcloud config set project TU_PROJECT_ID
```

En Firebase Console, agrega el proyecto de Google Cloud existente como proyecto
Firebase y habilita **Hosting** para crear el sitio predeterminado
`TU_PROJECT_ID.web.app`. No crees un proyecto Firebase distinto.

## Despliegue inicial

Ejecuta desde la raíz del proyecto. Usa un entorno/proyecto de pruebas primero.
El directorio `infra/terraform` no configura estado remoto automáticamente;
antes de trabajo en equipo, configura un backend GCS dedicado, con versionado y
acceso restringido (el estado Terraform contiene detalles sensibles).

### 1. Configurar Terraform y orígenes web

```powershell
Copy-Item infra\terraform\terraform.tfvars.example infra\terraform\terraform.tfvars
```

Completa los valores:

```hcl
project_id             = "TU_PROJECT_ID"
region                 = "us-central1"
firestore_location     = "nam5"
bigquery_location      = "US"
image_tag              = "v1"
db_tier                = "db-f1-micro"
db_availability_type   = "ZONAL"
speed_limit_kph        = 80
alert_email_from       = "FleetMonitor <alerts@TU_DOMINIO_VERIFICADO>"
alert_email_to         = "operaciones@TU_DOMINIO"
allowed_upload_origins = ["https://TU_PROJECT_ID.web.app"]
allowed_web_origins    = ["https://TU_PROJECT_ID.web.app"]
```

Incluye `http://localhost:5173` en ambos orígenes solo si vas a probar la PWA
localmente. Mantén dataset BigQuery y servicios en ubicaciones compatibles;
`US` es multi-región, Firestore `nam5` es multi-región.

Habilita APIs/crea el repositorio y los secretos vacíos:

```powershell
terraform -chdir=infra\terraform init
terraform -chdir=infra\terraform apply -target=google_project_service.apis
terraform -chdir=infra\terraform apply `
  -target=google_artifact_registry_repository.app `
  -target=google_secret_manager_secret.resend_api_key `
  -target=google_secret_manager_secret.db_admin_password
```

### 2. Cargar secretos

Crea una key en Resend y guarda su valor:

```powershell
$secureResendKey = Read-Host "API key de Resend" -AsSecureString
$resendKey = [System.Net.NetworkCredential]::new("", $secureResendKey).Password
$resendKey | gcloud secrets versions add fleetmonitor-resend-api-key --project TU_PROJECT_ID --data-file=-
Remove-Variable resendKey, secureResendKey
```

En **Cloud SQL > Users**, configura una contraseña administrativa para
`postgres`, y almacénala también en el secreto que crea Terraform:

```powershell
$securePassword = Read-Host "Contraseña de postgres" -AsSecureString
$password = [System.Net.NetworkCredential]::new("", $securePassword).Password
$password | gcloud secrets versions add fleetmonitor-db-admin-password --project TU_PROJECT_ID --data-file=-
Remove-Variable password, securePassword
```

No escribas esos valores en `terraform.tfvars`, `.env`, código, capturas ni
commits. La Function y el administrador necesitan acceso acotado a sus secretos.

### 3. Ejecutar CI, compilar y publicar la API

En **Cloud Build > Settings**, revisa la cuenta de ejecución. Concédele
`roles/artifactregistry.writer` para el repositorio y `roles/logging.logWriter`
si no están heredados. La config ejecuta pruebas Python (incluida la Function),
compila la PWA para comprobar tipos/build y publica la imagen del backend:

```powershell
$region = "us-central1"
$project = "TU_PROJECT_ID"
$tag = "v1"
gcloud builds submit --config cloudbuild.yaml `
  --substitutions "_REGION=$region,_REPOSITORY=fleetmonitor,_TAG=$tag" .
```

### 4. Aprovisionar Google Cloud

```powershell
terraform -chdir=infra\terraform apply
terraform -chdir=infra\terraform output
```

Terraform crea Cloud Run con escala mínima cero, API Gateway, Firestore,
PostgreSQL, tópicos Pub/Sub, tabla de BigQuery, permisos de Pub/Sub a BigQuery,
bucket privado, cuentas de servicio y secretos. La suscripción de alertas se
creará después de publicar la Function y pasar su URL a Terraform.

### 5. Conceder grants SQL y migrar el esquema

En **Cloud SQL > Cloud SQL Studio**, conéctate como `postgres` usando la contraseña
guardada en Secret Manager. En la base `postgres` concede conexión:

```sql
GRANT CONNECT ON DATABASE fleetmonitor TO "fleetmonitor-api@TU_PROJECT_ID.iam";
```

Selecciona la base `fleetmonitor` y concede permisos al usuario IAM del runtime:

```sql
GRANT USAGE, CREATE ON SCHEMA public TO "fleetmonitor-api@TU_PROJECT_ID.iam";
```

Terraform configura el usuario `fleetmonitor-api@TU_PROJECT_ID.iam` para IAM
Database Authentication. El servicio y Cloud Run Job se conectan por Cloud SQL
Connector con TLS; no agregues rangos IP autorizados ni uses `postgres` desde la
aplicación.

Ejecuta la migración como Cloud Run Job (no durante el arranque de instancias):

```powershell
$connection = terraform -chdir=infra\terraform output -raw cloud_sql_connection_name
$image = "$region-docker.pkg.dev/$project/fleetmonitor/fleetmonitor:$tag"
$dbUser = "fleetmonitor-api@$project.iam"
gcloud run jobs create fleetmonitor-migrate `
  --image $image --region $region `
  --service-account "fleetmonitor-api@$project.iam.gserviceaccount.com" `
  --command alembic --args upgrade,head `
  --set-env-vars "GOOGLE_CLOUD_PROJECT=$project,DB_INSTANCE_CONNECTION_NAME=$connection,DB_IAM_USER=$dbUser,DB_NAME=fleetmonitor" `
  --max-retries 0 --task-timeout 10m
gcloud run jobs execute fleetmonitor-migrate --region $region --wait
```

### 6. Desplegar Function de correo y activar reintentos

Terraform ya creó la cuenta de ejecución y permisos al secreto. Despliega la
Function HTTP gen2; Pub/Sub usará una suscripción push autenticada con token OIDC:

```powershell
$functionAccount = terraform -chdir=infra\terraform output -raw alert_function_service_account
gcloud functions deploy fleetmonitor-alert-email `
  --gen2 --runtime=python312 --region $region `
  --source=functions\alert_email `
  --entry-point=send_speed_alert --trigger-http --no-allow-unauthenticated `
  --service-account=$functionAccount `
  --set-secrets="RESEND_API_KEY=fleetmonitor-resend-api-key:latest" `
  --set-env-vars="ALERT_EMAIL_FROM=FleetMonitor <alerts@TU_DOMINIO_VERIFICADO>,ALERT_EMAIL_TO=operaciones@TU_DOMINIO" `
  --memory=256MiB --timeout=30s --max-instances=5
$functionUrl = gcloud functions describe fleetmonitor-alert-email `
  --gen2 --region $region --format="value(serviceConfig.uri)"
```

En `infra\terraform\terraform.tfvars`, agrega/actualiza:

```hcl
alert_function_url = "URL_DEVUELTA_EN_functionUrl"
```

Aplica Terraform de nuevo para crear el permiso de invocación y la suscripción
Pub/Sub con reintentos, deadline de 30 s y dead-letter:

```powershell
terraform -chdir=infra\terraform apply
```

La misma publicación alimenta dos suscripciones separadas: BigQuery recibe
todos los eventos y la suscripción de correo filtra `speeding=true`. Así se
evitan invocaciones de Function para cada telemetría normal. Un fallo de
escritura analítica no bloquea la entrega de correo, y viceversa. Verifica
mensajes reintentados y revisa `fleetmonitor-alerts-dead-letter-sub`.

### 7. Crear/restringir la API key de Gateway

1. En **APIs & Services > Credentials**, crea una API key dedicada.
2. Busca el Managed Service asociado al gateway:

   ```powershell
   gcloud api-gateway apis describe fleetmonitor-api --project $project `
     --format="value(managedService)"
   ```

3. Restringe la key al Managed Service devuelto y configura cuota de solicitudes.
   Si aplica al cliente web, añade el dominio Hosting a las restricciones de
   aplicación HTTP referrer.
4. Obtén `gateway_url` con `terraform output -raw gateway_url`. Prueba:

   ```powershell
   $api = terraform -chdir=infra\terraform output -raw gateway_url
   Invoke-RestMethod "$api/healthz?key=TU_API_KEY"
   ```

La key que usa el navegador será visible en los recursos estáticos. No la trates
como contraseña; limita servicios/cuotas, usa dominios de referrer cuando sea
compatible y añade autenticación real antes de datos sensibles.

### 8. Publicar la PWA en Firebase Hosting

En **Cloud Build > Settings**, concede a la cuenta de build `roles/firebasehosting.admin`
en el proyecto. El proyecto debe estar habilitado como Firebase y tener un sitio
Hosting predeterminado. Publica compilando con la URL del gateway y la key
restringida (ambas quedan visibles en la PWA; la key es pública):

```powershell
$api = terraform -chdir=infra\terraform output -raw gateway_url
$apiKey = "TU_API_KEY_RESTRINGIDA"
gcloud builds submit --config cloudbuild-web.yaml `
  --substitutions "_GATEWAY_URL=$api,_API_KEY=$apiKey" .
```

La PWA queda en `https://TU_PROJECT_ID.web.app`. Para build/deploy local:

```powershell
Set-Location web
$env:VITE_FLEETMONITOR_API_URL = "URL_DE_GATEWAY"
$env:VITE_FLEETMONITOR_API_KEY = "API_KEY_RESTRINGIDA"
npm ci
npm run build
npx firebase-tools deploy --only hosting --project TU_PROJECT_ID
Remove-Item Env:VITE_FLEETMONITOR_API_URL, Env:VITE_FLEETMONITOR_API_KEY
Set-Location ..
```

Para desarrollo local, ejecuta `npm run dev` y permite `http://localhost:5173`
en `allowed_web_origins` y `allowed_upload_origins`, luego reaplica Terraform.

### 9. Crear vista, modelo y resultados analíticos

En BigQuery Console o con `bq query`, reemplaza `PROJECT_ID` por el ID real y
ejecuta [analytics/01_views.sql](./analytics/01_views.sql). Espera a que lleguen
datos suficientes antes de ejecutar [analytics/02_train_model.sql](./analytics/02_train_model.sql).
El modelo ARIMA_PLUS usa velocidad promedio por minuto, y
[analytics/03_detect_anomalies.sql](./analytics/03_detect_anomalies.sql)
combina sus resultados con reglas para saltos GPS y detenciones prolongadas.

PowerShell para ejecutar las consultas:

```powershell
$project = "TU_PROJECT_ID"
$setupSql = (Get-Content analytics\01_views.sql -Raw).Replace("PROJECT_ID", $project)
bq query --project_id=$project --use_legacy_sql=false $setupSql
$trainSql = (Get-Content analytics\02_train_model.sql -Raw).Replace("PROJECT_ID", $project)
bq query --project_id=$project --use_legacy_sql=false $trainSql
$detectSql = (Get-Content analytics\03_detect_anomalies.sql -Raw).Replace("PROJECT_ID", $project)
bq query --project_id=$project --use_legacy_sql=false $detectSql
```

Programa `03_detect_anomalies.sql` desde **BigQuery > Scheduled queries** (por
ejemplo, cada 15 min). Habilita BigQuery Data Transfer API si Console lo solicita
y autoriza el principal de la consulta programada a leer telemetría/modelo y
escribir en el dataset. El SQL reemplaza la tabla de resultados con la ventana
reciente para evitar duplicados de ejecuciones repetidas.

### 10. Simular, etiquetar y evaluar anomalías

La prueba principal envía 50 vehículos cada 5 s durante 10 min. El simulador
inyecta picos de velocidad, detenciones y saltos GPS, pero mantiene las etiquetas
fuera del POST a la API; las guarda en CSV aparte:

```powershell
$env:FLEETMONITOR_API_KEY = "TU_API_KEY"
python scripts\simulate_fleet.py --base-url $api --vehicles 50 `
  --duration-seconds 600 --interval-seconds 5 `
  --anomaly-rate 0.05 --ground-truth ground_truth.csv
bq load --project_id=$project --source_format=CSV --skip_leading_rows=1 `
  --replace "fleetmonitor_analytics.ground_truth" ground_truth.csv
$evaluationSql = (Get-Content analytics\04_evaluate_model.sql -Raw).Replace("PROJECT_ID", $project)
bq query --project_id=$project --use_legacy_sql=false $evaluationSql
Remove-Item Env:FLEETMONITOR_API_KEY
```

El evaluador devuelve recall, precisión, VP, FN y FP a nivel vehículo/minuto.
Si el CSV abarca ejecuciones distintas, limpia/reemplaza primero la tabla de
etiquetas del periodo. El objetivo es recall ≥0,80 y precisión ≥0,70; si no se
alcanza, documenta el resultado medido y ajusta perfil, ventana/umbral del modelo
conservando separado el conjunto de etiquetas.

### 11. Configurar Looker Studio y observabilidad

En Looker Studio, crea un informe y selecciona **BigQuery** como conector.
Autoriza una identidad de solo lectura y usa `PROJECT_ID.fleetmonitor_analytics`.
Consulta [analytics/05_lookml_notes.md](./analytics/05_lookml_notes.md) para
configurar tabla particionada, tarjetas/series temporales, excesos por vehículo
y hora, mapa de calor, anomalías y retraso de ingesta.

En Cloud Monitoring, configura notificaciones por correo y políticas para:

- tasa de errores 5xx de Cloud Run/API Gateway;
- latencia p95 de solicitudes y tiempo de arranque en frío;
- instancias Cloud Run en reposo/escala a cero;
- retraso de suscripción `fleetmonitor-analytics` (objetivo <1 minuto);
- antigüedad de mensajes Pub/Sub, retries y mensajes en dead-letter;
- diferencia entre evento y correo recibido (objetivo <30 s);
- disponibilidad del endpoint y costos/cuotas de BigQuery/Firestore/Cloud SQL.

Los valores reales se capturan desde métricas y logs, no se rellenan por
anticipado. Configura presupuesto y alertas de facturación en Billing.

## Desarrollo local y pruebas

### API

Con Python 3.12 y ADC configurado para la identidad apropiada:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt -r functions\alert_email\requirements.txt
python -m pytest tests functions\alert_email
python -m uvicorn app.main:app --reload
```

El API local necesita acceso a Firestore, Pub/Sub, Storage y Cloud SQL. Para
cargas firmadas de Storage, ADC debe poder firmar usando la service account de
runtime. `GET /healthz` prueba solo el proceso web, no la dependencia de datos.

### Frontend

```powershell
Set-Location web
Copy-Item .env.example .env.local
# Edita .env.local con URL Gateway y API key de prueba restringida.
npm ci
npm run dev
```

### Terraform

Valida cambios de infraestructura antes de aplicarlos:

```powershell
terraform -chdir=infra\terraform fmt -check -recursive
terraform -chdir=infra\terraform validate
terraform -chdir=infra\terraform plan
```

## Despliegues posteriores y costos

- Etiqueta imágenes con un SHA/versionado inmutable. Después de compilar la
  imagen nueva, actualiza `image_tag` en `terraform.tfvars` y aplica Terraform;
  ejecuta migraciones compatibles antes de habilitar código que las use.
- PWA: actualiza la imagen en Firebase Hosting con `cloudbuild-web.yaml` al
  publicar un nuevo build.
- Define TTL/retención acorde a cumplimiento; la tabla analítica particionada
  permite filtrar fecha, y los logs deben tener retención limitada.
- `db-f1-micro` incurre en costo mientras la instancia exista, no escala a cero.
  Configura `db_availability_type = "REGIONAL"` y un tier adecuado para
  producción. El dataset BigQuery está en `US`; moverlo a región distinta exige
  planificar migración de datos.
- El bucket tiene versionado; crea una política de ciclo de vida antes de
  acumular evidencias/versiones antiguas.

## Destrucción controlada

Exporta datos y confirma backups antes de eliminar. Para destruir Cloud SQL,
cambia conscientemente `deletion_protection = false` en `main.tf`, aplica ese
cambio, y solo luego ejecuta `terraform destroy`. El bucket no se borra
automáticamente mientras contenga objetos; BigQuery está configurado para
conservar su contenido al quitar el dataset. El sitio Hosting se administra en
Firebase Console/CLI.
