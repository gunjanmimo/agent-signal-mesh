"""Environment-backed settings keep deployment choices outside application logic."""

import os
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Settings:
    postgres_dsn: str = os.getenv("POSTGRES_DSN", "postgresql://mesh:mesh@localhost:5432/mesh")
    redis_url: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    kafka_bootstrap_servers: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:19092")
    events_topic: str = os.getenv("KAFKA_EVENTS_TOPIC", "mesh.events")
    proposals_topic: str = os.getenv("KAFKA_PROPOSALS_TOPIC", "mesh.proposals")
    consumer_group: str = os.getenv("KAFKA_CONSUMER_GROUP", "agent-signal-mesh-v1")
    ollama_url: str = os.getenv("OLLAMA_URL", "http://localhost:11434")
    ollama_timeout_seconds: float = float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "25"))
    activity_channel: str = os.getenv("ACTIVITY_CHANNEL", "mesh.activity")
    simulator_interval_seconds: float = float(os.getenv("SIMULATOR_INTERVAL_SECONDS", "12"))
    log_level: str = os.getenv("LOG_LEVEL", "INFO")


settings = Settings()
