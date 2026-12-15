from urllib.parse import quote_plus

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Application
    APP_NAME: str = "optimization-service"
    DEBUG: bool = True
    HOST: str = "0.0.0.0"
    PORT: int = 8005

    # Servicios externos (nombres de contenedor de docker-compose.yml)
    VIVIENDA_API_URL: str = "http://harmoniwatts-vivienda-api:8082"
    ELECTRODOMESTICOS_API_URL: str = "http://harmoniwatts-electrodomesticos-api:8083"
    TARIFF_SERVICE_URL: str = "http://harmoniwatts-tariff-service:8006"
    PREDICTION_SERVICE_URL: str = "http://harmoniwatts-prediction-service:8000"
    NOTIFICATION_SERVICE_URL: str = "http://notification-service:8009"
    # Token compartido para /api/v1/internal/** de vivienda-api y electrodomesticos-api
    # (cabecera X-Service-Token). Debe ser el mismo valor en los tres servicios.
    HW_SERVICE_TOKEN: str = ""

    # BD propia
    # PostgreSQL
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = "Javascript#12"
    POSTGRES_DATABASE: str = "harmoniwatts"
    # Si se define, tiene prioridad sobre las variables POSTGRES_*
    DATABASE_URL: str | None = None

    MONGO_URL: str = "mongodb://mongo:27017"
    MONGO_DB: str = "harmoniwatts"
    RABBITMQ_URL: str = "amqp://guest:guest@rabbitmq:5672/"
    RABBITMQ_EXCHANGE: str = "harmoniwatts"

    # Parámetros de negocio
    HORIZONTE_HORAS: int = 48
    DEFAULT_LIMITE_OPORTUNIDADES: int = 10
    UMBRAL_PERIODO_CRITICO_PCT: float = 0.20  # 20% más caro
    PESO_COSTO_CONFORT_DEFAULT: float = 0.5   # 0=máx confort, 1=máx ahorro
    BALANCE_AHORRO_CONFORT_DEFAULT: int = 50
    # La API de electrodomésticos no expone horas desplazables: se usa este valor
    # para los electrodomésticos marcados como desplazables.
    HORAS_DESPLAZABLES_DEFAULT: int = 3
    BATCH_HORA: int = 5                        # 05:00 America/Bogota
    TZ: str = "America/Bogota"

    @property
    def database_url(self) -> str:
        if self.DATABASE_URL:
            return self.DATABASE_URL
        return (
            f"postgresql+psycopg://{quote_plus(self.POSTGRES_USER)}:{quote_plus(self.POSTGRES_PASSWORD)}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DATABASE}"
        )


settings = Settings()
