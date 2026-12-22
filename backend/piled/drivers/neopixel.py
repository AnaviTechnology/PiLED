from __future__ import annotations

import threading
import time

import numpy as np

from ..models import ColorOrder, LedProtocol, OutputConfig
from .base import DriverCapabilities, DriverStatus, DriverUnavailable, LedDriver

# Blinka can drive WS281x strips only on the PWM/PIO-capable pins D10, D12, D18, D21
# (GPIO 10/12/18/21). The ANAVI Miracle uHAT NeoPixel slot is wired to pin 12 = GPIO18.
NEOPIXEL_GPIO_PINS = {10: "D10", 12: "D12", 18: "D18", 21: "D21"}

WS_PROTOCOLS = (
    LedProtocol.WS2811,
    LedProtocol.WS2812B,
    LedProtocol.WS2813,
    LedProtocol.SK6812_RGB,
    LedProtocol.SK6812_RGBW,
)

_ORDER_MAP = {
    ColorOrder.RGB: "RGB",
    ColorOrder.RBG: "RBG",
    ColorOrder.GRB: "GRB",
    ColorOrder.GBR: "GBR",
    ColorOrder.BRG: "BRG",
    ColorOrder.BGR: "BGR",
}


def _release_pi5_pio() -> None:
    """Release the Pi 5 PIO resources held by the Blinka neopixel driver.

    The driver (adafruit_raspberry_pi5_neopixel_write) keeps the PIO in C
    statics and only muxes the pad to PIO on first use or when the GPIO
    changes. After a driver re-init on the same pin, blinka's DigitalInOut
    re-claims the line as a plain GPIO output and the pad stays on GPIO, so
    the PIO no longer reaches the pad and the strip goes dark (no error is
    raised). Calling free_pio() forces a full re-init, including the pad mux,
    on the next write.
    """
    try:
        from adafruit_raspberry_pi5_neopixel_write import free_pio

        free_pio()
    except Exception:
        pass  # not a Pi 5 (or module missing) - nothing to release


class NeoPixelDriver(LedDriver):
    """Addressable WS281x strip via Adafruit Blinka ``neopixel``.

    On Raspberry Pi 5 the BCM2712 has no DMA channel usable by rpi_ws281x, so
    Blinka's PIO-based driver (package ``Adafruit-Blinka-Raspberry-Pi5-Neopixel``)
    is used instead - this is the same stack as the ANAVI Miracle uHAT examples
    (``neopixel.NeoPixel(board.D18, n, ...)``). On Pi <= 4 Blinka uses PWM/DMA.
    """

    def __init__(self, output: OutputConfig):
        # Lazy import so the module loads (and is testable) without Blinka installed.
        try:
            import board
            import neopixel
        except Exception as exc:
            raise DriverUnavailable(f"Adafruit Blinka neopixel not available: {exc}")
        cfg = output.addressable
        if cfg is None:
            raise DriverUnavailable("not an addressable output")
        if cfg.protocol not in WS_PROTOCOLS:
            raise DriverUnavailable(f"protocol {cfg.protocol.value} not supported by the neopixel driver")
        if cfg.data_gpio not in NEOPIXEL_GPIO_PINS:
            raise DriverUnavailable(
                f"GPIO {cfg.data_gpio} cannot be driven by Blinka neopixel; use 10/12/18/21"
            )
        self._board = board
        self._np = neopixel
        self._cfg = cfg
        self._lock = threading.Lock()
        self._pixels = None
        self._status = DriverStatus(ok=False, detail="not initialized")
        self._channels = 4 if cfg.rgbw else 3

    def init(self) -> None:
        cfg = self._cfg
        _release_pi5_pio()  # force full PIO re-init (pad mux) on next write
        pin = getattr(self._board, NEOPIXEL_GPIO_PINS[cfg.data_gpio])
        order = _ORDER_MAP.get(cfg.color_order, "GRB")
        if cfg.rgbw and not order.endswith("W"):
            order += "W"
        # Retry briefly: right after a previous driver on the same pin was shut
        # down, the GPIO line can still be released asynchronously (EBUSY).
        pixels = None
        last_exc: Exception | None = None
        for _ in range(3):
            try:
                pixels = self._np.NeoPixel(
                    pin,
                    cfg.led_count,
                    bpp=self._channels,
                    brightness=1.0,  # brightness is applied to the frame by the engine/renderer
                    auto_write=False,
                    pixel_order=order,
                )
                break
            except Exception as exc:
                last_exc = exc
                time.sleep(0.2)
        if pixels is None:
            raise DriverUnavailable(f"neopixel init on GPIO{cfg.data_gpio} failed: {last_exc}")
        pixels.fill((0,) * self._channels)
        pixels.show()
        self._pixels = pixels
        self._status = DriverStatus(
            ok=True,
            detail=f"Adafruit Blinka neopixel GPIO{cfg.data_gpio} "
                   f"({NEOPIXEL_GPIO_PINS[cfg.data_gpio]}), order {order}",
        )

    def shutdown(self) -> None:
        with self._lock:
            if self._pixels is not None:
                try:
                    self._pixels.fill((0,) * self._channels)
                    self._pixels.show()
                    self._pixels.deinit()
                except Exception:
                    pass
                self._pixels = None
            _release_pi5_pio()
            self._status = DriverStatus(ok=True, detail="shutdown (LEDs off)")

    def write(self, frame: np.ndarray) -> None:
        with self._lock:
            if self._pixels is None:
                raise DriverUnavailable("driver not initialized")
            frame = np.asarray(frame, dtype=np.uint8)
            n = min(frame.shape[0], self._cfg.led_count)
            ch = self._channels
            vals = frame[:n, :ch]
            if self._cfg.reverse:
                vals = vals[::-1]
            # clamp the offset so we never write past the end of the strip
            off = min(self._cfg.offset, max(0, self._cfg.led_count - n))
            # one bulk slice assignment instead of a per-pixel Python loop
            self._pixels[off:off + n] = [tuple(row) for row in vals.tolist()]
            self._pixels.show()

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
