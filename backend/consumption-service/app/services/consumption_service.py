# app/services/consumption_service.py

from datetime import datetime, date
from typing import Optional, List, Dict, Any, Union
from app.repositories.consumption_repository import ConsumptionRepository
from app.models.consumption import (
    CurrentConsumptionResponse, 
    DailyTotalResponse
)
from app.config import settings
import structlog

logger = structlog.get_logger()


class ConsumptionService:
    def __init__(self, repository: ConsumptionRepository):
        self.repository = repository
    
    async def get_current_consumption(
        self, 
        no_contrat: Union[int, str],
        cod_retail: str
    ) -> CurrentConsumptionResponse:
        """
        Obtiene el consumo actual (última lectura)
        """
        latest = await self.repository.get_latest_reading(no_contrat, cod_retail)
        
        if not latest:
            logger.warning(
                "no_consumption_data_found",
                no_contrat=no_contrat,
                cod_retail=cod_retail
            )
            return CurrentConsumptionResponse(
                no_contrat=str(no_contrat),
                cod_comercializadora=cod_retail,
                cod_retail=cod_retail,
                current_power_kw=0.0,
                last_update=datetime.utcnow()
            )
        
        return CurrentConsumptionResponse(
            no_contrat=str(no_contrat),
            cod_comercializadora=cod_retail,
            serie_medidor=latest["serie_medidor"],
            current_power_kw=latest["valor_kwh"],
            last_update=latest["timestamp"]
        )
    
    async def get_daily_total(
        self,
        no_contrat: Union[int, str],
        cod_retail: str,
        target_date: Optional[date] = None,
        tz: Optional[str] = None,
    ) -> DailyTotalResponse:
        """
        Obtiene el consumo total acumulado del día con costo
        """
        if target_date is None:
            target_date = datetime.utcnow().date()
        tz = tz or settings.DEFAULT_TIMEZONE

        daily_stats = await self.repository.get_daily_total(no_contrat, cod_retail, target_date, tz)
        
        if not daily_stats:
            logger.info(
                "no_daily_data_found",
                no_contrat=no_contrat,
                cod_retail=cod_retail,
                date=target_date.isoformat()
            )
            return DailyTotalResponse(
                no_contrat=str(no_contrat),
                cod_comercializadora=cod_retail,
                cod_retail=cod_retail,
                date=target_date.isoformat(),
                total_consumption_kwh=0.0,
                total_cost_cop=0,
                average_power_kw=None,
                peak_power_kw=None,
                peak_hour=None
            )
        
        # Calcular variación vs día anterior
        yesterday_total = await self.repository.get_previous_day_total(no_contrat, cod_retail, target_date, tz)
        # TODO: se calcula pero DailyTotalResponse no lo expone; decidir si se agrega al contrato o se elimina.
        yesterday_variation = None  # noqa: F841
        if yesterday_total and yesterday_total > 0:
            yesterday_variation = (  # noqa: F841
                (daily_stats["total_consumption_kwh"] - yesterday_total) / yesterday_total * 100
            )
        
        return DailyTotalResponse(
            no_contrat=str(no_contrat),
            cod_comercializadora=cod_retail,
            serie_medidor=daily_stats["serie_medidor"],
            date=target_date.isoformat(),
            total_consumption_kwh=daily_stats["total_consumption_kwh"],
            total_cost_cop=daily_stats["total_cost_cop"],
            average_power_kw=daily_stats.get("average_power_kw"),
            peak_power_kw=daily_stats.get("peak_power_kw"),
            peak_hour=daily_stats.get("peak_hour")
        )
    
    async def get_hourly_days_series(
        self, 
        no_contrat: Union[int, str], 
        cod_retail: str,
        start: datetime,
        end_exclusive: datetime,
        tz: Optional[str] = None,
    ) -> Dict[str, List[float]]:
        """
        Retorna series horarias de consumo y costo para [start, end_exclusive)
        """
        tz = tz or settings.DEFAULT_TIMEZONE
        hourly_days_data, serie_medidor = await self.repository.get_hourly_days_consumption(
            no_contrat, cod_retail, start, end_exclusive, tz
        )
        # logger.info(f"Hourly days data - {hourly_days_data}")
        data_sorted = {
            fecha: sorted(registros, key=lambda x: x["hour"])
            for fecha, registros in sorted(hourly_days_data.items())
        }
        # logger.info(f"Hourly days data - {data_sorted}")
        days_data = {}
        for dia, values in data_sorted.items():
            # logger.info(f"Processing day - {dia}: {values}")
            labels=[f"{h:02d}:00" for h in range(24)]
            consumption = [0.0] * 24
            costs = [0.0] * 24
            for hour in range(24):
                item = values[hour] if hour < len(values) else None
                if item["hour"] == hour:
                    labels[hour] = f"{hour:02d}:00"
                    consumption[hour] = item["consumption_kwh"]
                    costs[hour] = item["total_cost"]
            logger.info(f"Processed day - {dia}: labels={labels}")
            days_data[dia] = {
                "labels": labels,
                "values_kwh": consumption,
                "values_cost": costs
            }

        return days_data, serie_medidor
        
    async def get_hourly_series(
        self, 
        no_contrat: Union[int, str], 
        cod_retail: str,
        start: datetime,
        end_exclusive: datetime,
        tz: Optional[str] = None,
    ) -> Dict[str, List[float]]:
        """
        Retorna series horarias de consumo y costo para un día completo (24 horas) en el rango [start, end_exclusive)
        """
        tz = tz or settings.DEFAULT_TIMEZONE
        hourly_data, serie_medidor = await self.repository.get_hourly_consumption(
            no_contrat, cod_retail, start, end_exclusive, tz
        )
        
        consumption = [0.0] * 24
        costs = [0.0] * 24
        
        for item in hourly_data:
            hour = item["hour"]
            consumption[hour] = item["consumption_kwh"]
            costs[hour] = item["total_cost"]
        
        return {
            "consumption_kwh": consumption,
            "costs_cop": costs
        }, serie_medidor
        
        
    async def get_raw_series(
        self, 
        no_contrat: Union[int, str], 
        cod_retail: str,
        start: datetime,
        end_exclusive: datetime,
        tz: Optional[str] = None,
    ) -> Dict[str, List[float]]:
        """
        Retorna series horarias de consumo y costo para [start, end_exclusive)
        """
        tz = tz or settings.DEFAULT_TIMEZONE
        data_series = await self.repository.get_raw_series_consumption(
            no_contrat, cod_retail, start, end_exclusive, tz
        )

    
        return data_series["serie_medidor"], data_series["raw_data"]
    
    async def get_daily_series(
        self, 
        no_contrat: Union[int, str], 
        cod_retail: str,
        year: int, 
        month: int,
        tz: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Retorna consumo diario para un mes completo
        """
        from calendar import monthrange
        days_in_month = monthrange(year, month)[1]
        
        start_date = date(year, month, 1)
        end_date = date(year, month, days_in_month)
        tz = tz or settings.DEFAULT_TIMEZONE

        daily_totals, serie_medidor = await self.repository.get_daily_totals(
            no_contrat, cod_retail, start_date, end_date, tz
        )
        
        labels = []
        values_kwh = []
        values_cost = []
        
        for day in range(1, days_in_month + 1):
            current_date = date(year, month, day)
            labels.append(current_date.isoformat())
            
            day_key = current_date.isoformat()
            if day_key in daily_totals:
                values_kwh.append(daily_totals[day_key]["kwh"])
                values_cost.append(daily_totals[day_key]["cost"])
            else:
                values_kwh.append(0.0)
                values_cost.append(0.0)
        
        return {
            "days_in_month": days_in_month,
            "labels": labels,
            "values_kwh": values_kwh,
            "values_cost": values_cost
        }, serie_medidor
    
    async def get_monthly_series(
        self, 
        no_contrat: Union[int, str], 
        cod_retail: str,
        year: int,
        tz: Optional[str] = None,
    ) -> Dict[str, List[float]]:
        """
        Retorna consumo mensual para un año
        """
        tz = tz or settings.DEFAULT_TIMEZONE
        monthly_totals, serie_medidor = await self.repository.get_monthly_totals(no_contrat, cod_retail, year, tz)
        
        values_kwh = [0.0] * 12
        values_cost = [0.0] * 12
        
        for month, data in monthly_totals.items():
            values_kwh[month - 1] = data["kwh"]
            values_cost[month - 1] = data["cost"]
        
        return {
            "values_kwh": values_kwh,
            "values_cost": values_cost
        }, serie_medidor
    
    async def get_yearly_series(
        self, 
        no_contrat: Union[int, str], 
        cod_retail: str,
        start_year: int, 
        end_year: int,
        tz: Optional[str] = None,
    ) -> Dict[str, List[float]]:
        """
        Retorna consumo anual para un rango de años
        """
        tz = tz or settings.DEFAULT_TIMEZONE
        values_kwh = []
        values_cost = []
        
        for year in range(start_year, end_year + 1):
            monthly_data, serie_medidor = await self.repository.get_monthly_totals(no_contrat, cod_retail, year, tz)
            total_kwh = sum(data["kwh"] for data in monthly_data.values())
            total_cost = sum(data["cost"] for data in monthly_data.values())
            values_kwh.append(total_kwh)
            values_cost.append(total_cost)
        
        return {
            "values_kwh": values_kwh,
            "values_cost": values_cost
        }, serie_medidor