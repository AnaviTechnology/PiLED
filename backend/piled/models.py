from __future__ import annotations

import ipaddress
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def normalize_brightness(v) -> int:
    """Brightness is user-facing 0-100 percent (100% == 255 PWM). Legacy stored
    values on the 0-255 scale (>100) are converted automatically."""
    v = int(v)
    if v > 100:
        v = round(v * 100 / 255)
    return max(0, min(100, v))


# LED count of a new strip.
DEFAULT_LED_COUNT = 30
# Full-on current of one color of one LED of a 12V 5050 strip: 20 mA per LED
# chip, with three LEDs in series.
DEFAULT_ANALOG_MA_PER_LED_CHANNEL = 20 / 3


class OutputKind(str, Enum):
    addressable = "addressable"
    analog = "analog"


class LedProtocol(str, Enum):
    WS2811 = "WS2811"
    WS2812B = "WS2812B"
    WS2813 = "WS2813"
    SK6812_RGB = "SK6812_RGB"
    SK6812_RGBW = "SK6812_RGBW"
    APA102 = "APA102"
    SK9822 = "SK9822"
    WS2801 = "WS2801"


class ChannelType(str, Enum):
    SINGLE = "single"
    CCT = "cct"
    RGB = "rgb"
    RGBW = "rgbw"
    RGBCCT = "rgbcct"


class ColorOrder(str, Enum):
    RGB = "RGB"
    GRB = "GRB"
    BRG = "BRG"
    RBG = "RBG"
    GBR = "GBR"
    BGR = "BGR"


class DriverBackend(str, Enum):
    """Hardware backend for addressable (WS281x-family) strips.

    Only the Adafruit Blinka neopixel backend is used: PIO-based on
    Raspberry Pi 5, and on Pi <= 4 Blinka drives rpi_ws281x (PWM/DMA)
    internally. The former direct rpi_ws281x driver was removed as
    redundant; a stored "ws281x" value is mapped to "auto".
    """

    AUTO = "auto"
    NEOPIXEL = "neopixel"


CHANNEL_COUNTS = {"single": 1, "cct": 2, "rgb": 3, "rgbw": 4, "rgbcct": 5}
CHANNEL_NAMES = {
    "single": ["w"],
    "cct": ["ww", "cw"],
    "rgb": ["r", "g", "b"],
    "rgbw": ["r", "g", "b", "w"],
    "rgbcct": ["r", "g", "b", "ww", "cw"],
}


class AddressableConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")

    protocol: LedProtocol = LedProtocol.WS2812B
    driver: DriverBackend = DriverBackend.AUTO

    @field_validator("driver", mode="before")
    @classmethod
    def _driver(cls, v):
        # legacy direct-rpi_ws281x backend was removed; Blinka neopixel covers it
        if isinstance(v, str) and v.lower() == "ws281x":
            return DriverBackend.AUTO
        return v

    led_count: int = Field(default=DEFAULT_LED_COUNT, ge=1, le=16384)
    data_gpio: int = 18
    clock_gpio: Optional[int] = None
    color_order: ColorOrder = ColorOrder.GRB
    rgbw: bool = False
    frequency: int = Field(default=800_000, ge=400_000, le=20_000_000)
    reverse: bool = False
    offset: int = Field(default=0, ge=0)
    # hardware brightness cap, 0-100 % (100% == 255 PWM duty)
    max_brightness: int = Field(default=100, ge=0, le=100)

    @field_validator("max_brightness", mode="before")
    @classmethod
    def _max_brightness_pct(cls, v):
        return normalize_brightness(v)
    voltage: int = Field(default=5, ge=1, le=24)
    ma_per_led: float = Field(default=60.0, gt=0)
    idle_ma: float = Field(default=1.0, ge=0)
    ma_per_channel: Optional[dict[str, float]] = None


class PwmChannel(BaseModel):
    model_config = ConfigDict(extra="ignore")

    gpio: int
    chip: int = 0
    channel: int = 0
    inverted: bool = False


# Red, green and blue channel GPIOs of ANAVI Light pHAT.
DEFAULT_ANALOG_GPIOS = (9, 11, 10)


class AnalogConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")

    channel_type: ChannelType = ChannelType.RGB
    channels: list[PwmChannel] = Field(default_factory=list)
    # software works on any GPIO; hardware needs PWM pins (sysfs chip/channel)
    backend: Literal["software", "hardware"] = "software"
    pwm_frequency: int = Field(default=100, ge=100, le=100_000)
    pwm_resolution: int = Field(default=8, ge=8, le=16)
    channel_order: str = "RGB"
    voltage: int = Field(default=12, ge=5, le=24)
    # only used to estimate the power draw
    led_count: int = Field(default=DEFAULT_LED_COUNT, ge=1, le=16384)
    ma_per_led_channel: float = Field(default=DEFAULT_ANALOG_MA_PER_LED_CHANNEL, gt=0)

    @model_validator(mode="after")
    def _default_channels(self):
        count = CHANNEL_COUNTS[self.channel_type.value]
        if not self.channels and count <= len(DEFAULT_ANALOG_GPIOS):
            self.channels = [PwmChannel(gpio=g) for g in DEFAULT_ANALOG_GPIOS[:count]]
        return self


# Default per-output current budget: 2 A (separate knob from the PSU budget).
DEFAULT_OUTPUT_MAX_MA = 2000.0


class OutputPowerConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")

    limiter_enabled: bool = True
    max_ma: float = Field(default=DEFAULT_OUTPUT_MAX_MA, gt=0)


class OutputConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    name: str = "Output"
    kind: OutputKind = OutputKind.addressable
    enabled: bool = True
    start_index: int = Field(default=0, ge=0)
    # 0-100 % (100% == 255)
    brightness: int = Field(default=100, ge=0, le=100)

    @field_validator("brightness", mode="before")
    @classmethod
    def _brightness_pct(cls, v):
        return normalize_brightness(v)
    addressable: Optional[AddressableConfig] = None
    analog: Optional[AnalogConfig] = None
    power: OutputPowerConfig = Field(default_factory=OutputPowerConfig)

    @property
    def channel_count(self) -> int:
        if self.kind == OutputKind.addressable:
            return 4 if (self.addressable and self.addressable.rgbw) else 3
        return CHANNEL_COUNTS[self.analog.channel_type.value] if self.analog else 3

    @property
    def length(self) -> int:
        if self.kind == OutputKind.addressable:
            return self.addressable.led_count if self.addressable else 0
        return 1

    @property
    def voltage(self) -> int:
        if self.kind == OutputKind.addressable:
            return self.addressable.voltage if self.addressable else 5
        return self.analog.voltage if self.analog else 12


class Segment(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int = 0
    name: str = "Segment"
    start: int = Field(default=0, ge=0)
    stop: int = Field(default=0, ge=0)
    on: bool = True
    # 0-100 % (100% == 255)
    brightness: int = Field(default=100, ge=0, le=100)

    @field_validator("brightness", mode="before")
    @classmethod
    def _brightness_pct(cls, v):
        return normalize_brightness(v)

    colors: list[list[int]] = Field(default_factory=lambda: [[0, 128, 0], [0, 0, 0], [0, 0, 0]])
    effect: str = "solid"
    speed: int = Field(default=128, ge=0, le=255)
    intensity: int = Field(default=128, ge=0, le=255)
    palette: Optional[str] = None
    reverse: bool = False
    group: int = Field(default=1, ge=1)
    spacing: int = Field(default=0, ge=0)

    def clean_colors(self) -> list[list[int]]:
        out = []
        for c in self.colors[:3]:
            c = (list(c) + [0, 0, 0])[:3]
            out.append([max(0, min(255, int(v))) for v in c])
        while len(out) < 3:
            out.append([0, 0, 0])
        return out


# Default PSU budget for the automatic current limiter: 2 A.
# Single source of truth for the default max PSU current (API + tests).
DEFAULT_MAX_PSU_MA = 2000.0


class PowerSettings(BaseModel):
    model_config = ConfigDict(extra="ignore")

    limiter_enabled: bool = True
    max_psu_ma: float = Field(default=DEFAULT_MAX_PSU_MA, gt=0)
    per_output_enabled: bool = False
    safety_reserve_ma: float = Field(default=0.0, ge=0)
    refresh_hz: float = Field(default=10.0, gt=0)


class WledSettings(BaseModel):
    """WLED API emulation (Home Assistant). It needs no login, like WLED."""

    model_config = ConfigDict(extra="ignore")

    enabled: bool = True
    # IP addresses or networks allowed to use it; empty means any
    allowed_ips: list[str] = Field(default_factory=list)

    @field_validator("allowed_ips")
    @classmethod
    def _networks(cls, v):
        return [str(ipaddress.ip_network(a.strip(), strict=False)) for a in v if a.strip()]


class Preset(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int = 0
    name: str = "Preset"
    quick: str = ""
    data: dict = Field(default_factory=dict)


# How long a new playlist entry is shown, in seconds.
DEFAULT_PLAYLIST_SECONDS = 10.0


class PlaylistItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    preset: int
    duration: float = Field(default=DEFAULT_PLAYLIST_SECONDS, ge=0.5, le=6500)  # seconds


class Playlist(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str = "Playlist"
    quick: str = ""
    items: list[PlaylistItem] = Field(min_length=1, max_length=100)
    repeat: int = Field(default=0, ge=0)  # times to play, 0 = forever
    shuffle: bool = False
    end: Optional[int] = None  # preset shown after the last repeat


class Palette(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    name: str
    colors: list[list[int]]
