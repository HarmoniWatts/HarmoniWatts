from urllib.parse import quote_plus

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Application
    APP_NAME: str = "optimization-service"

    # Servicios externos (nombres de contenedor de docker-compose.yml)
    VIVIENDA_API_URL: str = "http://harmoniwatts-vivienda-api:8082"
    ELECTRODOMESTICOS_API_URL: str = "http://harmoniwatts-electrodomesticos-api:8083"
    TARIFF_SERVICE_URL: str = "http://harmoniwatts-tariff-service:8006"
    PREDICTION_SERVICE_URL: str = "http://harmoniwatts-prediction-service:8000"
    # Token compartido para /api/v1/internal/** de vivienda-api y electrodomesticos-api
    # (cabecera X-Service-Token). Debe ser el mismo valor en los tres servicios.
    HW_SERVICE_TOKEN: str = ""

    # BD propia
    # PostgreSQL
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = ""
    POSTGRES_DATABASE: str = "harmoniwatts"
    # Si se define, tiene prioridad sobre las variables POSTGRES_*
    DATABASE_URL: str | None = None

    MONGO_URL: str = "mongodb://harmoniwatts-mongodb:27017"
    MONGO_DB: str = "harmoniwatts"
    # Vacío = sin eventos: el servicio no escucha ni publica (hoy no hay RabbitMQ desplegado).
    RABBITMQ_URL: str = ""
    RABBITMQ_EXCHANGE: str = "harmoniwatts"

    # Parámetros de negocio
    HORIZONTE_HORAS: int = 48
    # La API de electrodomésticos no expone horas desplazables: se usa este valor
    # para los electrodomésticos marcados como desplazables.
    HORAS_DESPLAZABLES_DEFAULT: int = 3
    # Balance ahorro/confort si la vivienda no lo guardó o vivienda-api no responde (HAR-40)
    BALANCE_AHORRO_CONFORT_DEFAULT: int = 50
    BATCH_HORA: int = 5                        # 05:00 America/Bogota
    CORS_ORIGINS: str = "http://localhost:4200"  # separados por coma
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
