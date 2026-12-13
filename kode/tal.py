"""Små talhjælpere: robust omregning af Yahoo-værdier og dansk talformat i rapporterne."""
from __future__ import annotations

import math


def som_tal(x) -> float | None:
    """Float, eller None hvis værdien mangler eller er NaN (Yahoo bruger begge dele)."""
    try:
        if x is None:
            return None
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def dk(text: str) -> str:
    """Engelsk talformat (1,234.5) -> dansk (1.234,5)."""
    return text.replace(",", "X").replace(".", ",").replace("X", ".")


def pct(x) -> str:
    return "n/a" if x is None else dk(f"{x * 100:.1f}") + " %"


def num(x, d: int = 2) -> str:
    return "n/a" if x is None else dk(f"{x:,.{d}f}")


def big(x) -> str:
    """Store tal i mio./mia."""
    if x is None:
        return "n/a"
    a = abs(x)
    if a >= 1e9:
        return dk(f"{x / 1e9:,.2f}") + " mia."
    if a >= 1e6:
        return dk(f"{x / 1e6:,.1f}") + " mio."
    return num(x, 0)
