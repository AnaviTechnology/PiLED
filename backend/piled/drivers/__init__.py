from __future__ import annotations

import logging

from ..models import LedProtocol, OutputConfig, OutputKind
from .base import DriverCapabilities, DriverStatus, DriverUnavailable, LedDriver
from .simulated import SimulatedDriver

log = logging.getLogger("piled.drivers")

WS_PROTOCOLS = (
    LedProtocol.WS2811,
    LedProtocol.WS2812B,
    LedProtocol.WS2813,
    LedProtocol.SK6812_RGB,
    LedProtocol.SK6812_RGBW,
)


def create_driver(output: OutputConfig, simulate: bool = False) -> LedDriver:
    if output.kind == OutputKind.addressable:
        cfg = output.addressable
        pixels = cfg.led_count if cfg else 0
        channels = 4 if (cfg and cfg.rgbw) else 3
        protocol = cfg.protocol.value if cfg else "SIMULATED"
        if not simulate and cfg is not None:
            if cfg.protocol in WS_PROTOCOLS:
                # Single WS281x backend: Adafruit Blinka neopixel (PIO on Pi 5,
                # rpi_ws281x via Blinka on Pi <= 4)
                try:
                    from .neopixel import NeoPixelDriver

                    driver = NeoPixelDriver(output)
                    driver.init()
                    log.info("output %s: using Blinka neopixel hardware driver", output.id)
                    return driver
                except Exception as exc:
                    log.warning("output %s: neopixel backend unavailable (%s); using simulated driver",
                                output.id, exc)
            elif cfg.protocol in (LedProtocol.APA102, LedProtocol.SK9822):
                try:
                    from .spi import SpiDriver

                    driver = SpiDriver(output)
                    driver.init()
                    log.info("output %s: using SPI hardware driver", output.id)
                    return driver
                except Exception as exc:
                    log.warning("output %s: SPI unavailable (%s); using simulated driver", output.id, exc)
            else:
                log.warning("output %s: protocol %s has no hardware driver on this platform; simulated",
                            output.id, cfg.protocol.value)
        return SimulatedDriver("addressable", pixels=pixels, channels=channels,
                               rgbw=bool(cfg and cfg.rgbw), protocol=protocol)
    cfg = output.analog
    channels = output.channel_count
    if not simulate and cfg is not None:
        try:
            if cfg.backend == "software":
                from .softpwm import SoftPwmDriver

                driver = SoftPwmDriver(cfg)
            else:
                from .pwm import PwmDriver

                driver = PwmDriver(cfg)
            driver.init()
            log.info("output %s: using %s PWM driver", output.id, cfg.backend)
            return driver
        except Exception as exc:
            log.warning("output %s: PWM unavailable (%s); using simulated driver", output.id, exc)
    return SimulatedDriver("analog", channels=channels, protocol="PWM-SIM")


__all__ = [
    "LedDriver",
    "DriverStatus",
    "DriverCapabilities",
    "DriverUnavailable",
    "SimulatedDriver",
    "create_driver",
]
