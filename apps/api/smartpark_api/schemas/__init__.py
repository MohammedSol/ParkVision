from typing import Literal

from pydantic import BaseModel


class ServiceInfo(BaseModel):
    service: str = "smartpark-api"
    version: str


class Health(ServiceInfo):
    status: Literal["ok"] = "ok"
