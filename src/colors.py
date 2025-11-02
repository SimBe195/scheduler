from math import pow

from PySide6.QtGui import QColor


def legible_text_color(bg_color: QColor) -> QColor:
    # Relative luminance in linear sRGB (WCAG 2.1)
    def ch(u: int) -> float:
        x = u / 255.0
        return x / 12.92 if x <= 0.04045 else pow((x + 0.055) / 1.055, 2.4)

    L = 0.2126 * ch(bg_color.red()) + 0.7152 * ch(bg_color.green()) + 0.0722 * ch(bg_color.blue())
    return QColor("black") if L > 0.5 else QColor("white")
