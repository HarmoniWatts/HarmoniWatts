import secrets

from fastapi import Depends, Header, Path
from sqlalchemy.orm import Session

from app.config import settings
from app.core.exceptions import UnauthorizedError
from app.repositories.db import get_db
from app.repositories.mongo_repo import MongoRepo
from app.repositories.optimization_repo import OptimizationRepo
from app.clients.http_client import HTTPClient
from app.clients.user_client import UserClient
from app.clients.tariff_client import TariffClient
from app.clients.prediction_client import PredictionClient
from app.services.ventanas_service import VentanasService
from app.services.periodos_service import PeriodosService
from app.services.cargas_service import CargasService
from app.services.recomendaciones_service import RecomendacionesService
from app.services.plan_service import PlanService
from app.services.decisiones_service import DecisionesService
from app.services.simulacion_service import SimulacionService
from app.services.ahorro_service import AhorroService
from app.services.preferencia_service import PreferenciaService
from app.events.publisher import EventPublisher


def token_usuario(authorization: str = Header("")) -> str:
    """Cabecera Authorization del usuario: se reenvía a las APIs, que validan el JWT y la propiedad."""
    if not authorization.startswith("Bearer "):
        raise UnauthorizedError("Falta el token del usuario")
    return authorization


def token_servicio(x_service_token: str = Header("")) -> None:
    """Rutas por contrato: solo para otros servicios, como /api/v1/internal/** de las APIs Java."""
    esperado = settings.HW_SERVICE_TOKEN.strip()
    if not esperado or not secrets.compare_digest(esperado.encode(), x_service_token.encode()):
        raise UnauthorizedError("Token de servicio inválido o ausente")


async def get_http_client():
    http = HTTPClient()
    try:
        yield http
    finally:
        await http.close()


async def vivienda_del_usuario(
    id_vivienda: int = Path(ge=1),
    authorization: str = Depends(token_usuario),
    http: HTTPClient = Depends(get_http_client),
) -> int:
    """id de la vivienda, después de comprobar con vivienda-api que es del usuario del token (401 / 404)."""
    await UserClient(http).vivienda_usuario(id_vivienda, authorization)
    return id_vivienda


def get_ranking_service(http: HTTPClient = Depends(get_http_client), db: Session = Depends(get_db)) -> VentanasService:
    """El ranking del usuario se calcula en el momento; de la base de datos solo lee su balance (HAR-40)."""
    return VentanasService(UserClient(http), TariffClient(http), PredictionClient(http), OptimizationRepo(db))


def get_mongo_repo() -> MongoRepo:
    return MongoRepo()


def get_optimization_repo(db: Session = Depends(get_db), mongo: MongoRepo = Depends(get_mongo_repo)) -> OptimizationRepo:
    return OptimizationRepo(db, mongo)


def get_ventanas_service(db: Session = Depends(get_db), mongo: MongoRepo = Depends(get_mongo_repo)) -> VentanasService:
    http = HTTPClient()
    return VentanasService(UserClient(http), TariffClient(http), PredictionClient(http), OptimizationRepo(db, mongo), mongo)


def get_periodos_service(db: Session = Depends(get_db), mongo: MongoRepo = Depends(get_mongo_repo)) -> PeriodosService:
    http = HTTPClient()
    return PeriodosService(UserClient(http), TariffClient(http), OptimizationRepo(db, mongo), mongo)


def get_periodos_usuario_service(http: HTTPClient = Depends(get_http_client)) -> PeriodosService:
    """HAR-30 para el usuario: solo la tarifa de la ubicación de su vivienda, sin base de datos."""
    return PeriodosService(UserClient(http), TariffClient(http))


def get_cargas_service(db: Session = Depends(get_db), mongo: MongoRepo = Depends(get_mongo_repo)) -> CargasService:
    return CargasService(UserClient(HTTPClient()), OptimizationRepo(db, mongo))


def get_recomendaciones_service(db: Session = Depends(get_db), mongo: MongoRepo = Depends(get_mongo_repo)) -> RecomendacionesService:
    return RecomendacionesService(OptimizationRepo(db, mongo), mongo)


def get_plan_service(db: Session = Depends(get_db), mongo: MongoRepo = Depends(get_mongo_repo)) -> PlanService:
    return PlanService(OptimizationRepo(db, mongo), mongo)


def get_decisiones_service(db: Session = Depends(get_db), mongo: MongoRepo = Depends(get_mongo_repo)) -> DecisionesService:
    return DecisionesService(OptimizationRepo(db, mongo), mongo, EventPublisher())


def get_simulacion_service(
    db: Session = Depends(get_db),
    mongo: MongoRepo = Depends(get_mongo_repo),
    http: HTTPClient = Depends(get_http_client),
) -> SimulacionService:
    """HAR-36: necesita la tarifa, el confort y el perfil del aparato, además de la recomendación."""
    return SimulacionService(OptimizationRepo(db, mongo), UserClient(http), TariffClient(http))


def get_preferencia_service(
    db: Session = Depends(get_db),
    mongo: MongoRepo = Depends(get_mongo_repo),
    http: HTTPClient = Depends(get_http_client),
) -> PreferenciaService:
    """HAR-40: guarda el balance y recalcula las ventanas y recomendaciones de hoy de la vivienda."""
    repo = OptimizationRepo(db, mongo)
    ventanas = VentanasService(UserClient(http), TariffClient(http), PredictionClient(http), repo, mongo)
    return PreferenciaService(repo, ventanas, RecomendacionesService(repo, mongo))


def get_ahorro_service(db: Session = Depends(get_db), mongo: MongoRepo = Depends(get_mongo_repo)) -> AhorroService:
    return AhorroService(OptimizationRepo(db, mongo))
