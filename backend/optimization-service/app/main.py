from fastapi import FastAPI
from app.api.routers import oportunidades, periodos_criticos, cargas_flexibles, recomendaciones, plan, decisiones
from app.tasks.batch_diario import scheduler
from app.repositories.db import engine
from app.domain.models import Base

app = FastAPI(title="optimization-service", version="1.0.0")

app.include_router(oportunidades.router, prefix="/api/v1/optimization")
app.include_router(periodos_criticos.router, prefix="/api/v1/optimization")
app.include_router(cargas_flexibles.router, prefix="/api/v1/optimization")
app.include_router(recomendaciones.router, prefix="/api/v1/optimization")
app.include_router(plan.router, prefix="/api/v1/optimization")
app.include_router(decisiones.router, prefix="/api/v1/optimization")

@app.on_event("startup")
async def startup():
    Base.metadata.create_all(bind=engine)
    scheduler.start()

@app.on_event("shutdown")
async def shutdown():
    scheduler.shutdown()