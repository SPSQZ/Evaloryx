from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the Evaloryx Person 1 backend."""

    app_env: str = "development"
    github_token: str = ""
    github_api_base: str = "https://api.github.com"
    allowed_github_hosts: str = "api.github.com,github.com,raw.githubusercontent.com"

    # Bounded investigation limits
    max_repositories: int = 5
    max_files_per_repository: int = 35
    max_file_bytes: int = 200_000
    max_tree_entries: int = 5000
    max_search_requests_per_job: int = 12
    max_call_depth: int = 3
    github_concurrency: int = 4
    http_timeout_seconds: float = 25.0

    # Persistence and Knowledge Index
    job_ttl_seconds: int = 3600
    max_active_jobs: int = 12
    database_path: str = "data/evaloryx.db"
    analysis_version: str = "1.0.0"

    # Configurable AI reasoning (Gemini, OpenAI, or OpenAI-compatible)
    llm_provider: str = "auto"  # auto | gemini | openai | none
    llm_base_url: str = ""
    llm_api_key: str = ""
    gemini_api_key: str = ""
    openai_api_key: str = ""
    llm_model: str = ""
    llm_timeout_seconds: float = 30.0
    llm_max_context_chars: int = 24000

    cors_origins: str = "*"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def allowed_hosts_set(self) -> set[str]:
        return {
            host.strip().lower()
            for host in self.allowed_github_hosts.split(",")
            if host.strip()
        }

    @property
    def cors_origins_list(self) -> list[str]:
        if self.cors_origins.strip() == "*":
            return ["*"]
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
