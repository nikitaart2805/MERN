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


settings = Settings()
