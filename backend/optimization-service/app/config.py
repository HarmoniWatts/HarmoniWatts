from flask.templating import Environment
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    
    # Application
    APP_NAME: str = "optimization-service"
    ENVIRONMENT: Environment = Environment.DEVELOPMENT
    DEBUG: bool = True
    HOST: str = "0.0.0.0"
    PORT: int = 8005

    # Servicios externos
    USER_SERVICE_URL: str = "http://user-service:8002"
    TARIFF_SERVICE_URL: str = "http://tariff-service:8006"
    PREDICTION_SERVICE_URL: str = "http://prediction-service:8004"
    NOTIFICATION_SERVICE_URL: str = "http://notification-service:8009"

    # BD propia
    # PostgreSQL
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = "Javascript#12"
    POSTGRES_DATABASE: str = "harmoniwatts"
    
    DATABASE_URL: str = f"postgresql+psycopg2://{POSTGRES_USER}:{POSTGRES_PASSWORD}@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DATABASE}"
    
    MONGO_URL: str = "mongodb://mongo:27017"
    MONGO_DB: str = "harmoniwatts"
    RABBITMQ_URL: str = "amqp://guest:guest@rabbitmq:5672/"

    # Parámetros de negocio
    HORIZONTE_HORAS: int = 48
    DEFAULT_LIMITE_OPORTUNIDADES: int = 10
    UMBRAL_PERIODO_CRITICO_PCT: float = 0.20  # 20% más caro
    PESO_COSTO_CONFORT_DEFAULT: float = 0.5   # 0=máx confort, 1=máx ahorro
    BALANCE_AHORRO_CONFORT_DEFAULT: int = 50
    BATCH_HORA: int = 5                        # 05:00 America/Bogota
    TZ: str = "America/Bogota"

settings = Settings()