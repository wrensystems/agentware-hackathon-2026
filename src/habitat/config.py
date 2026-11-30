"""Configuration: read once from the environment (and an optional ``.env``), then passed explicitly.

There is no silent provider fallback anywhere: if ``provider`` is ``"none"`` the inference gateway refuses
every request, and only the scripted (model-free) inhabitant can run.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def load_dotenv(path: str | Path = ".env") -> dict[str, str]:
    """Minimal ``KEY=VALUE`` loader. Existing environment variables win. Returns what it set."""
    p = Path(path)
    loaded: dict[str, str] = {}
    if not p.is_file():
        return loaded
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and value and key not in os.environ:
            os.environ[key] = value
            loaded[key] = value
    return loaded


@dataclass
class Settings:
    home: Path = field(default_factory=lambda: Path(".habitat"))
    host: str = "127.0.0.1"
    port: int = 8642

    # inference provider — explicit, never inferred
    provider: str = "none"                         # "openai" | "openai-compatible" | "anthropic" (declared only) | "none"
    openai_api_key: str | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    # "openai-compatible" provider (see habitat.gateway.providers and docs/adr/0013): any endpoint speaking the
    # Responses dialect. The key itself is read from the env var *named* by provider_api_key_env.
    provider_base_url: str | None = None
    provider_api_key_env: str | None = None
    provider_api_key: str | None = field(default=None, repr=False)
    provider_models: list[str] = field(default_factory=list)
    provider_price_in: float | None = None         # US dollars per 1M tokens
    provider_price_cached: float | None = None
    provider_price_out: float | None = None
    provider_unmetered: bool = False
    model: str = "gpt-6.2-sol"
    reasoning_effort: str = "medium"
    max_output_tokens: int = 6000

    # spending (US dollars)
    spend_ceiling_usd: float = 2.00
    mission_budget_usd: float = 0.75
    spend_store: Path = field(default_factory=lambda: Path.home() / ".cognitive-habitat" / "spend.db")

    # mission limits
    max_turns: int = 40
    mission_seconds: int = 600
    lease_seconds: int = 300

    # inhabitant runtimes, in rotation order: attempt 0 uses the first, a replacement uses the next
    runtimes: list[str] = field(default_factory=lambda: ["openai-agents", "reference"])

    # the habitat's own initiative: evaluate responsibilities' detectors while serving
    proactive: bool = True

    # web
    web_provider: str = "auto"                     # "auto" (keenable -> wikipedia -> arxiv) | "fixture"
    keenable_api_key: str | None = None
    user_agent: str = "cognitive-habitat/0.1 (+https://github.com/wrensystems/agentware-hackathon-2026)"

    @property
    def db_path(self) -> Path:
        return self.home / "habitat.db"

    @property
    def vault_path(self) -> Path:
        return self.home / "vault"

    @property
    def inbox_path(self) -> Path:
        return self.home / "inbox"

    @property
    def traces_path(self) -> Path:
        return self.home / "traces"

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    @classmethod
    def from_env(cls, *, dotenv: str | Path | None = ".env") -> "Settings":
        if dotenv:
            load_dotenv(dotenv)
        env = os.environ
        key = env.get("OPENAI_API_KEY") or None
        s = cls(
            home=Path(env.get("HABITAT_HOME", ".habitat")),
            host=env.get("HABITAT_HOST", "127.0.0.1"),
            port=int(env.get("HABITAT_PORT", "8642")),
            provider=env.get("HABITAT_PROVIDER", "openai" if key else "none"),
            openai_api_key=key,
            openai_base_url=env.get("HABITAT_OPENAI_BASE_URL", "https://api.openai.com/v1"),
            model=env.get("HABITAT_MODEL", "gpt-6.2-sol"),
            reasoning_effort=env.get("HABITAT_REASONING_EFFORT", "medium"),
            max_output_tokens=int(env.get("HABITAT_MAX_OUTPUT_TOKENS", "6000")),
            spend_ceiling_usd=float(env.get("HABITAT_SPEND_CEILING_USD", "2.00")),
            mission_budget_usd=float(env.get("HABITAT_MISSION_BUDGET_USD", "0.75")),
            max_turns=int(env.get("HABITAT_MAX_TURNS", "40")),
            mission_seconds=int(env.get("HABITAT_MISSION_SECONDS", "600")),
            lease_seconds=int(env.get("HABITAT_LEASE_SECONDS", "300")),
            runtimes=[r.strip() for r in env.get("HABITAT_RUNTIMES", "openai-agents,reference").split(",") if r.strip()],
            web_provider=env.get("HABITAT_WEB_PROVIDER", "auto"),
            proactive=env.get("HABITAT_PROACTIVE", "1") not in ("0", "false", "no"),
            keenable_api_key=env.get("KEENABLE_API_KEY") or None,
        )
        s.provider_base_url = env.get("HABITAT_PROVIDER_BASE_URL") or None
        s.provider_api_key_env = env.get("HABITAT_PROVIDER_API_KEY_ENV") or None
        if s.provider_api_key_env:
            s.provider_api_key = env.get(s.provider_api_key_env) or None
        s.provider_models = [m.strip() for m in env.get("HABITAT_PROVIDER_MODELS", "").split(",") if m.strip()]
        for attr, name in (("provider_price_in", "HABITAT_PROVIDER_PRICE_IN"),
                           ("provider_price_cached", "HABITAT_PROVIDER_PRICE_CACHED"),
                           ("provider_price_out", "HABITAT_PROVIDER_PRICE_OUT")):
            raw = env.get(name)
            if raw:
                try:
                    setattr(s, attr, float(raw))
                except ValueError:
                    setattr(s, attr, float("nan"))   # rejected (fail closed) by habitat.gateway.resolve_provider
        s.provider_unmetered = env.get("HABITAT_PROVIDER_UNMETERED", "0") in ("1", "true", "yes")
        if env.get("HABITAT_SPEND_STORE"):
            s.spend_store = Path(env["HABITAT_SPEND_STORE"])
        return s
