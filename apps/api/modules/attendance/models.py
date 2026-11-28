import datetime as dt
from enum import Enum

from sqlalchemy import Date, ForeignKey, Index, String, Time, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from core.db import Base, TenantModel, pg_enum


class AttendanceStatus(str, Enum):
    PRESENT = "present"
    ABSENT = "absent"
    LEAVE = "leave"      # paid
    HOLIDAY = "holiday"  # paid


class Attendance(Base, TenantModel):
    __tablename__ = "attendance"
    __table_args__ = (UniqueConstraint("shop_id", "staff_id", "date"), Index(None, "shop_id", "date"))
    staff_id: Mapped[str] = mapped_column(ForeignKey("staff.id", ondelete="CASCADE"))
    date: Mapped[dt.date] = mapped_column(Date)
    status: Mapped[AttendanceStatus] = mapped_column(pg_enum(AttendanceStatus))
    check_in: Mapped[dt.time | None] = mapped_column(Time)
    check_out: Mapped[dt.time | None] = mapped_column(Time)
    notes: Mapped[str | None] = mapped_column(String(500))
