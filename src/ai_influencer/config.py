from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    fal_key: str = Field(default="", alias="FAL_KEY")

    ig_user_id: str = Field(default="", alias="IG_USER_ID")
    ig_access_token: str = Field(default="", alias="IG_ACCESS_TOKEN")

    public_image_base_url: str = Field(default="", alias="PUBLIC_IMAGE_BASE_URL")

    s3_bucket: str = Field(default="", alias="S3_BUCKET")
    s3_region: str = Field(default="us-east-1", alias="S3_REGION")
    s3_access_key: str = Field(default="", alias="S3_ACCESS_KEY")
    s3_secret_key: str = Field(default="", alias="S3_SECRET_KEY")

    character_name: str = Field(default="Aria", alias="CHARACTER_NAME")
    character_reference_image_url: str = Field(
        default="", alias="CHARACTER_REFERENCE_IMAGE_URL"
    )

    posts_per_day: int = Field(default=2, alias="POSTS_PER_DAY")
    timezone: str = Field(default="Europe/Berlin", alias="TIMEZONE")

    # Compliance — critical for survival under 2025 Meta AI moderation regime
    account_created_at: str = Field(default="", alias="ACCOUNT_CREATED_AT")
    require_approval: bool = Field(default=True, alias="REQUIRE_APPROVAL")
    kill_switch_file: str = Field(default=".kill_switch", alias="KILL_SWITCH_FILE")
    approval_queue_dir: str = Field(default="queue", alias="APPROVAL_QUEUE_DIR")
    warmup_days: int = Field(default=21, alias="WARMUP_DAYS")
    quiet_hours_start: int = Field(default=2, alias="QUIET_HOURS_START")
    quiet_hours_end: int = Field(default=5, alias="QUIET_HOURS_END")
    max_posts_per_24h: int = Field(default=25, alias="MAX_POSTS_PER_24H")

    # Integrations
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    telegram_bot_token: str = Field(default="", alias="TELEGRAM_BOT_TOKEN")
    telegram_chat_id: str = Field(default="", alias="TELEGRAM_CHAT_ID")
    web_username: str = Field(default="admin", alias="WEB_USERNAME")
    web_password: str = Field(default="", alias="WEB_PASSWORD")

    meta_webhook_verify_token: str = Field(default="", alias="META_WEBHOOK_VERIFY_TOKEN")
    meta_app_secret: str = Field(default="", alias="META_APP_SECRET")
    dm_auto_reply: bool = Field(default=False, alias="DM_AUTO_REPLY")


settings = Settings()
