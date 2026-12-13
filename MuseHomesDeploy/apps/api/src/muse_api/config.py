from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Muse Homes API"
    app_env: str = "development"
    database_url: str = "sqlite:///./muse_homes.db"
    allowed_origins: str = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5500,http://127.0.0.1:5500,https://homes.musetribe.online,https://muse-homes.vercel.app"
    allowed_origin_regex: str = r"https://muse-homes(?:-[a-z0-9-]+)*\.vercel\.app"
    trusted_hosts: str = "localhost,127.0.0.1,homes.musetribe.online,muse-homes.vercel.app,*.vercel.app"
    paystack_webhook_secret: str = ""
    paystack_secret_key: str = ""
    dojah_app_id: str = ""
    dojah_secret_key: str = ""
    dojah_base_url: str = "https://sandbox.dojah.io"
    kyc_mock_mode: bool = True
    identity_hmac_key: str = ""
    otp_pepper: str = ""
    termii_api_key: str = ""
    termii_base_url: str = ""
    termii_sender_id: str = ""
    termii_whatsapp_device: str = ""
    termii_whatsapp_otp_enabled: bool = False
    email_otp_provider: str = "resend"
    resend_api_key: str = ""
    resend_sender: str = Field(
        default="",
        validation_alias=AliasChoices("RESEND_SENDER", "EMAIL_FROM"),
    )
    postmark_server_token: str = ""
    postmark_sender: str = ""
    dev_otp_email_enabled: bool = False
    dev_otp_mock_delivery_enabled: bool = True
    dev_otp_email_transport: str = "memory"
    dev_otp_email_host: str = "127.0.0.1"
    dev_otp_email_port: int = 1025
    dev_otp_email_sender: str = "otp@musehomes.local"
    dev_otp_memory_rate_limit_enabled: bool = False
    otp_delivery_timeout_seconds: int = 8
    rekognition_project_version_arn: str = ""
    aws_region: str = "eu-west-1"
    celery_broker_url: str = "redis://localhost:6379/0"
    object_storage_endpoint: str = ""
    object_storage_bucket: str = "muse-private-media"
    object_storage_access_key: str = ""
    object_storage_secret_key: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]

    @property
    def host_allowlist(self) -> list[str]:
        return [host.strip() for host in self.trusted_hosts.split(",") if host.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()

