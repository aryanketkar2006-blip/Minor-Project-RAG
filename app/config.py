from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = ""
    rag_api_key: str = ""

    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    llm_api_key: str = ""
    llm_model: str = "gemini-3.5-flash-lite"
    fallback_base_url: str = ""
    fallback_api_key: str = ""
    fallback_model: str = ""

    embed_model: str = "BAAI/bge-small-en-v1.5"
    embed_cache_dir: str = ".model_cache"

    top_k: int = 5
    min_similarity: float = 0.55


@lru_cache
def get_settings() -> Settings:
    return Settings()
