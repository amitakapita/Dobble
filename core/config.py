from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_TITLE: str = "Dobble Online"
    CORS_ORIGINS: list[str] = ["*"]  # tighten in production

    # Game rules
    MAX_PLAYERS: int = 8
    MIN_PLAYERS: int = 2
    DOBBLE_ORDER: int = 7          # projective plane order → 57 cards, trimmed to 55
    CARDS_IN_DECK: int = 55
    SYMBOLS_PER_CARD: int = 8      # order + 1

    class ConfigDict:
        env_file = ".env"


settings = Settings()
