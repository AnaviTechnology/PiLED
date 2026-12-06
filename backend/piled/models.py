from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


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
    led_count: int = Field(default=30, ge=1, le=16384)
    data_gpio: int = 18
    clock_gpio: Optional[int] = None
    color_order: ColorOrder = ColorOrder.GRB
    rgbw: bool = False
    frequency: int = Field(default=800_000, ge=400_000, le=20_000_000)
    reverse: bool = False
    offset: int = Field(default=0, ge=0)
    max_brightness: int = Field(default=255, ge=1, le=255)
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


class AnalogConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")

    channel_type: ChannelType = ChannelType.RGB
    channels: list[PwmChannel] = Field(default_factory=list)
    pwm_frequency: int = Field(default=1000, ge=100, le=100_000)
    pwm_resolution: int = Field(default=8, ge=8, le=16)
    channel_order: str = "RGB"
    voltage: int = Field(default=12, ge=5, le=24)
    max_ma: dict[str, float] = Field(
        default_factory=lambda: {"r": 500.0, "g": 500.0, "b": 500.0, "w": 500.0, "ww": 500.0, "cw": 500.0}
    )


class OutputPowerConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")

    limiter_enabled: bool = True
    max_ma: float = Field(default=2000.0, gt=0)


class OutputConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    name: str = "Output"
    kind: OutputKind = OutputKind.addressable
    enabled: bool = True
    start_index: int = Field(default=0, ge=0)
    brightness: int = Field(default=255, ge=0, le=255)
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
    brightness: int = Field(default=255, ge=0, le=255)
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


class PowerSettings(BaseModel):
    model_config = ConfigDict(extra="ignore")

    limiter_enabled: bool = True
    max_psu_ma: float = Field(default=10_000.0, gt=0)
    per_output_enabled: bool = False
    safety_reserve_ma: float = Field(default=0.0, ge=0)
    refresh_hz: float = Field(default=10.0, gt=0)


class Preset(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int = 0
    name: str = "Preset"
    quick: str = ""
    data: dict = Field(default_factory=dict)


class Palette(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    name: str
    colors: list[list[int]]
