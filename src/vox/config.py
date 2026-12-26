from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv(override=False)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "sqlite:///./vox.db"
    mongo_url: str = ""
    extractor_mode: str = "demo"
    openai_model: str = "gpt-4.1-mini"
    api_token: str = ""
