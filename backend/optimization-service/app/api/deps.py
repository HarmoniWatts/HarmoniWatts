from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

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
from app.events.publisher import EventPublisher


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def get_current_token(token: str = Depends(oauth2_scheme)) -> str:
    return token


def get_http_client() -> HTTPClient:
    return HTTPClient()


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


def get_cargas_service(db: Session = Depends(get_db), mongo: MongoRepo = Depends(get_mongo_repo)) -> CargasService:
    return CargasService(UserClient(HTTPClient()), OptimizationRepo(db, mongo))


def get_recomendaciones_service(db: Session = Depends(get_db), mongo: MongoRepo = Depends(get_mongo_repo)) -> RecomendacionesService:
    return RecomendacionesService(OptimizationRepo(db, mongo), mongo)


def get_plan_service(db: Session = Depends(get_db), mongo: MongoRepo = Depends(get_mongo_repo)) -> PlanService:
    return PlanService(OptimizationRepo(db, mongo), mongo)


def get_decisiones_service(db: Session = Depends(get_db), mongo: MongoRepo = Depends(get_mongo_repo)) -> DecisionesService:
    return DecisionesService(OptimizationRepo(db, mongo), mongo, EventPublisher())