from functools import lru_cache

from google.cloud import firestore, pubsub_v1, storage
from google.auth import impersonated_credentials
import google.auth
import google.auth.transport.requests

from app.config import get_settings


@lru_cache
def get_firestore_client():
    settings = get_settings()
    return firestore.Client(
        project=settings.google_cloud_project,
        database=settings.firestore_database,
    )


@lru_cache
def get_publisher():
    return pubsub_v1.PublisherClient()


@lru_cache
def get_storage_client():
    return storage.Client(project=get_settings().google_cloud_project)


@lru_cache
def get_signing_credentials():
    settings = get_settings()
    source_credentials, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/cloud-platform"]
    )
    request = google.auth.transport.requests.Request()
    source_credentials.refresh(request)
    return impersonated_credentials.Credentials(
        source_credentials=source_credentials,
        target_principal=f"fleetmonitor-api@{settings.google_cloud_project}.iam.gserviceaccount.com",
        target_scopes=["https://www.googleapis.com/auth/devstorage.read_write"],
        lifetime=900,
    )
