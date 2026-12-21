"""Yapılandırılmış çıktı şemaları (Pydantic).

LLM'den gelen JSON bu şemalarla doğrulanır. Şemaya uymayan çıktı reddedilir
veya v3'te hata mesajıyla birlikte modele geri gönderilir (self-correction).
"""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class Kriter(BaseModel):
    kriter: str
    puan: float


class DuyuruBilgisi(BaseModel):
    ders: str
    tur: Literal["proje", "sinav", "odev", "diger"]
    baslik: str = ""
    son_tarih: str | None = Field(None, description="YYYY-MM-DD")
    saat: str | None = Field(None, description="HH:MM (24 saat)")
    teslim_yontemi: str | None = None
    teslim_adresi: str | None = None
    grup_buyuklugu_max: int | None = None
    gereksinimler: list[str] = []
    degerlendirme: list[Kriter] = []
    onemli_notlar: list[str] = []

    @field_validator("son_tarih")
    @classmethod
    def _tarih(cls, v):
        if v is not None and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
            raise ValueError("son_tarih 'YYYY-MM-DD' biçiminde olmalı")
        return v

    @field_validator("saat")
    @classmethod
    def _saat(cls, v):
        if v is not None and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v):
            raise ValueError("saat 'HH:MM' (24 saat) biçiminde olmalı")
        return v


class Gorev(BaseModel):
    ders: str
    gorev: str
    tahmini_saat: float
    son_tarih: str


class PlanGunu(BaseModel):
    tarih: str
    ders: str
    gorev: str
    saat: float

    @field_validator("tarih")
    @classmethod
    def _tarih(cls, v):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
            raise ValueError("tarih 'YYYY-MM-DD' biçiminde olmalı")
        return v


class Plan(BaseModel):
    plan: list[PlanGunu]
    notlar: list[str] = []
