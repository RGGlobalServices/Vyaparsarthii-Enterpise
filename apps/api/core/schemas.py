from decimal import Decimal
from typing import Annotated, Generic, TypeVar

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

T = TypeVar("T")


def _no_float(v):
    # JSON numbers arrive as float; go through str so 0.1 stays 0.1 and extra decimals are rejected.
    return str(v) if isinstance(v, float) else v


_dec = BeforeValidator(_no_float)
MoneyIn = Annotated[Decimal, _dec, Field(ge=0, max_digits=12, decimal_places=2)]
PositiveMoney = Annotated[Decimal, _dec, Field(gt=0, max_digits=12, decimal_places=2)]
QtyIn = Annotated[Decimal, _dec, Field(gt=0, max_digits=12, decimal_places=3)]
StockIn = Annotated[Decimal, _dec, Field(ge=0, max_digits=12, decimal_places=3)]
GstRate = Annotated[Decimal, _dec, Field(ge=0, le=100, max_digits=5, decimal_places=2)]


class InModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class OutModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
