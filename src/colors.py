"""Colours, with no dependency on the UI toolkit."""

from dataclasses import dataclass

# Named colours a hand-written or older file may carry; everything the app
# writes itself is a "#rrggbb" string.
_NAMED = {
    "black": (0, 0, 0),
    "white": (255, 255, 255),
    "red": (255, 0, 0),
    "green": (0, 128, 0),
    "blue": (0, 0, 255),
    "yellow": (255, 255, 0),
    "cyan": (0, 255, 255),
    "magenta": (255, 0, 255),
    "gray": (128, 128, 128),
    "grey": (128, 128, 128),
}


@dataclass(frozen=True)
class Color:
    """An opaque 8-bit sRGB colour."""

    red: int
    green: int
    blue: int

    def __post_init__(self) -> None:
        for channel in (self.red, self.green, self.blue):
            if not 0 <= channel <= 255:
                raise ValueError(f"{channel} is not an 8-bit colour channel")

    @classmethod
    def parse(cls, text: str) -> "Color":
        """Read ``"#rrggbb"`` or one of the basic colour names."""
        key = text.strip().lower()
        if key in _NAMED:
            return cls(*_NAMED[key])

        if not key.startswith("#") or len(key) != 7:
            raise ValueError(f"Ungültige Farbangabe: {text!r}")

        try:
            return cls(int(key[1:3], 16), int(key[3:5], 16), int(key[5:7], 16))
        except ValueError as error:
            raise ValueError(f"Ungültige Farbangabe: {text!r}") from error

    @property
    def hex(self) -> str:
        return f"#{self.red:02x}{self.green:02x}{self.blue:02x}"

    def __str__(self) -> str:
        return self.hex


BLACK = Color(0, 0, 0)
WHITE = Color(255, 255, 255)
DEFAULT_EMPLOYEE_COLOR = Color(255, 0, 0)


def legible_text_color(bg_color: Color) -> Color:
    # Relative luminance in linear sRGB (WCAG 2.1)
    def ch(u: int) -> float:
        x = u / 255.0
        return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4

    L = 0.2126 * ch(bg_color.red) + 0.7152 * ch(bg_color.green) + 0.0722 * ch(bg_color.blue)
    return BLACK if L > 0.5 else WHITE
