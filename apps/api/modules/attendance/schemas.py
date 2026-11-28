import datetime as dt

from pydantic import Field, field_validator, model_validator

from core.schemas import InModel, OutModel
from modules.attendance.models import AttendanceStatus


def _naive(value: dt.time | None) -> dt.time | None:
    if value is not None and value.tzinfo is not None:
        raise ValueError("time must not include a timezone (it is shop local time)")
    return value


class AttendanceUpsert(InModel):
    """POST replaces the whole record for (staff_id, date); omitted optional fields become null."""

    staff_id: str
    date: dt.date
    status: AttendanceStatus
    check_in: dt.time | None = None
    check_out: dt.time | None = None
    notes: str | None = Field(default=None, max_length=500)

    _times = field_validator("check_in", "check_out")(_naive)


class AttendanceUpdate(InModel):
    status: AttendanceStatus | None = None
    check_in: dt.time | None = None
    check_out: dt.time | None = None
    notes: str | None = Field(default=None, max_length=500)

    _times = field_validator("check_in", "check_out")(_naive)

    @model_validator(mode="after")
    def _no_null(self):
        if "status" in self.model_fields_set and self.status is None:
            raise ValueError("status cannot be null")
        return self


class AttendanceOut(OutModel):
    id: str
    staff_id: str
    date: dt.date
    status: AttendanceStatus
    check_in: dt.time | None
    check_out: dt.time | None
    notes: str | None
    created_at: dt.datetime
    updated_at: dt.datetime


class AttendanceMonth(OutModel):
    staff_id: str
    month: int
    year: int
    present: int
    absent: int
    leave: int
    holiday: int
    records: list[AttendanceOut]
