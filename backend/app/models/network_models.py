"""Network and VPN state models."""

from datetime import datetime
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.base import TimestampMixin


class VpnSession(TimestampMixin, Base):
    """OpenVPN connection lifecycle inside Kali."""

    __tablename__ = "vpn_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    vm_id: Mapped[int] = mapped_column(ForeignKey("virtual_machines.id", ondelete="CASCADE"), nullable=False)
    profile_name: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="disconnected", nullable=False)
    tun_interface: Mapped[str] = mapped_column(String(32), default="tun0", nullable=False)
    vpn_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    remote_endpoint: Mapped[str | None] = mapped_column(String(128), nullable=True)
    pid: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    connected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    disconnected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    vm: Mapped["VirtualMachine"] = relationship(back_populates="vpn_sessions")


class NetworkInterface(TimestampMixin, Base):
    """Observed network interfaces inside the selected Kali VM."""

    __tablename__ = "network_interfaces"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    vm_id: Mapped[int] = mapped_column(ForeignKey("virtual_machines.id", ondelete="CASCADE"), nullable=False)
    interface_name: Mapped[str] = mapped_column(String(32), nullable=False)
    mac_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ipv4_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ipv6_address: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_up: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    gateway: Mapped[str | None] = mapped_column(String(64), nullable=True)
    dns_servers: Mapped[str | None] = mapped_column(String(255), nullable=True)

    vm: Mapped["VirtualMachine"] = relationship(back_populates="network_interfaces")
