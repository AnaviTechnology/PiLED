from __future__ import annotations

import threading

import numpy as np

from ..models import ColorOrder, LedProtocol, OutputConfig
from .base import DriverCapabilities, DriverStatus, DriverUnavailable, LedDriver

try:
    from rpi_ws281x import Color as WsColor
    from rpi_ws281x import ws as _ws
except Exception:
    _ws = None
    WsColor = None

PWM_GPIO_CHANNEL = {12: 0, 18: 0, 13: 1, 19: 1}

_STRIP_TYPES = None


def _strip_type(protocol: LedProtocol, order: ColorOrder, rgbw: bool) -> int:
    global _STRIP_TYPES
    if _ws is None:
        raise DriverUnavailable("rpi_ws281x not installed")
    if protocol in (LedProtocol.SK6812_RGB, LedProtocol.SK6812_RGBW) or rgbw:
        return _ws.WS2811_STRIP_SK6812W if rgbw else _ws.WS2811_STRIP_SK6812
    mapping = {
        ColorOrder.RGB: _ws.WS2811_STRIP_RGB,
        ColorOrder.RBG: _ws.WS2811_STRIP_RBG,
        ColorOrder.GRB: _ws.WS2811_STRIP_GRB,
        ColorOrder.GBR: _ws.WS2811_STRIP_GBR,
        ColorOrder.BRG: _ws.WS2811_STRIP_BRG,
        ColorOrder.BGR: _ws.WS2811_STRIP_BGR,
    }
    return mapping[order]


class WS281xDriver(LedDriver):
    def __init__(self, output: OutputConfig):
        if _ws is None:
            raise DriverUnavailable("rpi_ws281x library not available on this platform")
        cfg = output.addressable
        if cfg is None:
            raise DriverUnavailable("not an addressable output")
        if cfg.data_gpio not in PWM_GPIO_CHANNEL:
            raise DriverUnavailable(
                f"GPIO {cfg.data_gpio} cannot be driven by rpi_ws281x PWM; use 12/13/18/19"
            )
        self._cfg = cfg
        self._output = output
        self._lock = threading.Lock()
        self._strip = None
        self._status = DriverStatus(ok=False, detail="not initialized")
        self._channels = 4 if cfg.rgbw else 3

    def init(self) -> None:
        cfg = self._cfg
        channel = PWM_GPIO_CHANNEL[cfg.data_gpio]
        strip = _ws.ws2811_t()
        strip.freq = cfg.frequency
        strip.dma = 10
        strip.channel[channel].gpio_num = cfg.data_gpio
        strip.channel[channel].invert = 0
        strip.channel[channel].brightness = cfg.max_brightness
        strip.channel[channel].count = cfg.led_count
        strip.channel[channel].strip_type = _strip_type(cfg.protocol, cfg.color_order, cfg.rgbw)
        other = 1 - channel
        strip.channel[other].count = 0
        rc = _ws.ws2811_init(strip)
        if rc != 0:
            raise DriverUnavailable(f"ws2811_init failed (rc={rc}); check permissions/devices")
        self._strip = strip
        self._status = DriverStatus(ok=True, detail=f"rpi_ws281x GPIO{cfg.data_gpio} ch{channel}")

    def shutdown(self) -> None:
        with self._lock:
            if self._strip is not None:
                n = self._cfg.led_count
                for i in range(n):
                    if self._channels == 4:
                        _ws.ws2811_led_set(self._strip, i, WsColor(0, 0, 0, 0))
                    else:
                        _ws.ws2811_led_set(self._strip, i, WsColor(0, 0, 0))
                _ws.ws2811_render(self._strip)
                _ws.ws2811_fini(self._strip)
                self._strip = None
            self._status = DriverStatus(ok=True, detail="shutdown (LEDs off)")

    def write(self, frame: np.ndarray) -> None:
        with self._lock:
            if self._strip is None:
                raise DriverUnavailable("driver not initialized")
            frame = np.asarray(frame, dtype=np.uint8)
            n = min(frame.shape[0], self._cfg.led_count)
            off = self._cfg.offset
            for i in range(n):
                j = n - 1 - i if self._cfg.reverse else i
                r, g, b = int(frame[j, 0]), int(frame[j, 1]), int(frame[j, 2])
                if self._channels == 4 and frame.shape[1] > 3:
                    _ws.ws2811_led_set(self._strip, i + off, WsColor(r, g, b, int(frame[j, 3])))
                else:
                    _ws.ws2811_led_set(self._strip, i + off, WsColor(r, g, b))
            _ws.ws2811_render(self._strip)

    def status(self) -> DriverStatus:
        with self._lock:
            return self._status.model_copy()

    def capabilities(self) -> DriverCapabilities:
        return DriverCapabilities(
            kind="addressable",
            hardware=True,
            protocol=self._cfg.protocol.value,
            pixels=self._cfg.led_count,
            channels=self._channels,
            rgbw=self._cfg.rgbw,
            max_fps=60,
        )
