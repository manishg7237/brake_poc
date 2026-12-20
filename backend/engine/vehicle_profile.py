"""Vehicle profile + measurement models (Pydantic) and manual-applicability check."""
from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


class Measurements(BaseModel):
    front_disc_thickness_mm: Optional[float] = Field(None, ge=0, le=100)
    rear_disc_thickness_mm: Optional[float] = Field(None, ge=0, le=100)
    front_pad_lining_mm: Optional[float] = Field(None, ge=0, le=50)
    rear_pad_lining_mm: Optional[float] = Field(None, ge=0, le=50)
    handbrake_pad_lining_mm: Optional[float] = Field(None, ge=0, le=50)
    front_disc_runout_um: Optional[float] = Field(None, ge=0, le=5000)
    rear_disc_runout_um: Optional[float] = Field(None, ge=0, le=5000)
    handbrake_lever_clicks: Optional[int] = Field(None, ge=0, le=60)


class ServiceEntry(BaseModel):
    date: Optional[date] = None
    mileage_km: Optional[float] = Field(None, ge=0)
    description: str = Field("", max_length=500)


class VehicleProfile(BaseModel):
    manufacturer: str = "Aston Martin"
    model: str = "V8 Vantage"
    variant: Optional[str] = Field(None, max_length=80)
    manufacturing_year: Optional[int] = Field(None, ge=1990, le=2100)
    vin: Optional[str] = Field(None, max_length=17)
    mileage_km: Optional[float] = Field(None, ge=0, le=2_000_000)
    previous_owners: Optional[int] = Field(None, ge=0, le=50)
    driver_usage: Optional[Literal["single", "multiple"]] = None
    usage_type: Optional[Literal["private", "commercial"]] = None
    driving_conditions: Optional[str] = Field(None, max_length=300)
    last_service_date: Optional[date] = None
    last_service_mileage_km: Optional[float] = Field(None, ge=0)
    last_brake_fluid_date: Optional[date] = None
    last_brake_pad_date: Optional[date] = None
    last_brake_disc_date: Optional[date] = None
    service_history: list[ServiceEntry] = Field(default_factory=list)
    symptoms: Optional[str] = Field(None, max_length=1000)
    measurements: Measurements = Field(default_factory=Measurements)

    @field_validator("vin")
    @classmethod
    def vin_clean(cls, v):
        if v is None or v == "":
            return None
        v = v.strip().upper()
        if not v.isalnum():
            raise ValueError("VIN must be alphanumeric")
        return v


def check_applicability(p: VehicleProfile) -> dict:
    """The uploaded manual is the Aston Martin V8 Vantage brake section. Its extractable text does not state which
    model years or variants it covers, so those can be flagged but never confirmed."""
    manufacturer_ok = "aston" in p.manufacturer.lower()
    model_txt = f"{p.model} {p.variant or ''}".lower()
    model_ok = "vantage" in model_txt and "v12" not in model_txt
    ok = manufacturer_ok and model_ok
    notes: list[str] = []
    if not manufacturer_ok:
        notes.append(f"The uploaded manual is for Aston Martin vehicles; '{p.manufacturer}' is not covered.")
    elif not model_ok:
        notes.append(f"The uploaded manual covers the Aston Martin V8 Vantage only; '{p.model} {p.variant or ''}'.strip() is not covered.".replace("'.strip()", "'"))
    else:
        notes.append("Manufacturer and model match the uploaded manual (Aston Martin V8 Vantage).")
        notes.append("The manual's extractable text does not state which model years or variants it covers, so "
                     f"year {p.manufacturing_year or 'â€”'} / variant {p.variant or 'â€”'} could not be verified against it.")
    return {"supported": ok, "manufacturer_ok": manufacturer_ok, "model_ok": model_ok, "variant_verified": False,
            "model_year_verified": False, "notes": notes}
