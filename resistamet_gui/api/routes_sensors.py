"""The auxiliary sensors: which there are, and whether one works.

A reading here goes nowhere but to the caller. A run opens the sensor itself
(``session/aux_log.py``).
"""
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from ..sensors import available_sensors, sensor_label
from ..session.manager import MeasurementSession, SensorUnreadable, SessionBusy
from ..session.status import SensorDriver, SensorReadout
from .app import busy_as_conflict, get_session, require_token

router = APIRouter(prefix="/sensors", tags=["sensors"], dependencies=[Depends(require_token)])


class SensorRequest(BaseModel):
    driver: str = Field(min_length=1)
    address: str = Field(min_length=1)


@router.get("")
def list_sensors() -> List[SensorDriver]:
    return [SensorDriver(driver=name, label=sensor_label(name)) for name in available_sensors()]


@router.post("/read")
def read_sensor(body: SensorRequest,
                session: MeasurementSession = Depends(get_session)) -> SensorReadout:
    """One reading, now. 409 during a run, which has the port; 422 for a driver
    there is none of; 503 with the reason when the sensor does not answer."""
    if body.driver not in available_sensors():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                             detail=f"no sensor driver '{body.driver}'")
    try:
        return session.read_sensor(body.driver, body.address)
    except SessionBusy as exc:
        raise busy_as_conflict(exc)
    except SensorUnreadable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
