"""mDNS announcement so Home Assistant discovers PiLED as a WLED device.

AI-generated (OpenCode).
"""
from __future__ import annotations

import asyncio
import logging
import socket

from zeroconf import IPVersion, ServiceInfo
from zeroconf.asyncio import AsyncZeroconf

from .wled import lan_addresses, mac_address

log = logging.getLogger("piled.discovery")

SERVICE_TYPE = "_wled._tcp.local."


def service_info(mac: str, addresses: list[str], port: int) -> ServiceInfo:
    name = f"PiLED-{mac[-6:]}"
    return ServiceInfo(
        SERVICE_TYPE,
        f"{name}.{SERVICE_TYPE}",
        addresses=[socket.inet_aton(a) for a in addresses],
        port=port,
        properties={"mac": mac},
        server=f"{name.lower()}.local.",
    )


async def advertise_loop(engine, port: int, interval: float = 10.0) -> None:
    """Keep the announcement in line with the settings and addresses, which
    may both change (and the network may come up after PiLED)."""
    zeroconf = None
    announced: list[str] = []
    try:
        while True:
            wanted = lan_addresses() if engine.wled_settings.enabled else []
            if wanted != announced:
                try:
                    if zeroconf:
                        await zeroconf.async_close()  # withdraws the service
                        zeroconf, announced = None, []
                    if wanted:
                        zeroconf = AsyncZeroconf(ip_version=IPVersion.V4Only)
                        await zeroconf.async_register_service(
                            service_info(mac_address(engine), wanted, port),
                            allow_name_change=True,
                        )
                        announced = wanted
                        log.info("announcing %s on %s port %s", SERVICE_TYPE, ", ".join(wanted), port)
                except Exception as exc:
                    engine.diag.error("discovery", repr(exc))
                    log.warning("mDNS announcement failed: %s", exc)
            await asyncio.sleep(interval)
    finally:
        if zeroconf:
            await zeroconf.async_close()
