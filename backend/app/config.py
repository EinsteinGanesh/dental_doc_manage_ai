from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    sarvam_api_key: str = ""
    sarvam_stt_model: str = "saaras:v4"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    supabase_url: str = ""
    supabase_service_role_key: str = ""

    whatsapp_verify_token: str = "dental_hospital_verify_token"
    whatsapp_access_token: str = Field(
        default="",
        validation_alias=AliasChoices("WHATSAPP_ACCESS_TOKEN", "WHATSAPP_TOKEN"),
    )
    whatsapp_phone_number_id: str = ""
    doctor_whatsapp_phone: str = ""

    clinic_timezone: str = "Asia/Kolkata"
    default_slot_minutes: int = 30
    require_auth: bool = False
    allowed_origins: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000,https://*.vercel.app",
        validation_alias=AliasChoices("ALLOWED_ORIGINS", "CORS_ORIGINS"),
    )
    cron_secret: str = ""


settings = Settings()
