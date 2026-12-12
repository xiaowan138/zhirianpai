# -*- coding: utf-8 -*-
"""主题配色与通用样式常量"""
from PySide6.QtGui import QFontDatabase, QFont

# 深色卡片配色（与班级电脑夜间/投影环境友好）
C = {
    "bg":          "#161a30",
    "bg_alpha":    "rgba(22, 26, 48, 0.88)",
    "card":        "rgba(37, 44, 80, 0.72)",
    "card_solid":  "#1f2544",
    "card2":       "#252c50",
    "accent":      "#4f8cff",
    "accent2":     "#8a6cff",
    "text":        "#eef2ff",
    "sub":         "#9aa6c8",
    "line":        "rgba(255, 255, 255, 0.10)",
    "danger":      "#ff6b81",
    "ok":          "#3ddc97",
    "warn":        "#ffc857",
}

_FONT_CANDIDATES = ["Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC"]


def ui_font(size: int = 10, bold: bool = False) -> QFont:
    """返回一个可用中文字体（探测不到字体库时直接用首选字体名，交给 Qt 兜底）"""
    families = QFontDatabase.families()
    if families:
        name = next((f for f in _FONT_CANDIDATES if f in families), "")
        f = QFont(name) if name else QFont()
    else:
        f = QFont(_FONT_CANDIDATES[0])
    f.setPointSizeF(size)
    f.setBold(bold)
    return f


def scale_font(base: float, factor: float, minimum: float = 8.0, maximum: float = 32.0) -> float:
    return max(minimum, min(maximum, base * factor))


# 触屏友好的菜单样式（项高加大，避免手指误触）
MENU_QSS = f"""
QMenu {{
    background: #252527;
    border: 1px solid rgba(255,255,255,0.12);
    border-radius: 10px;
    padding: 6px;
    color: {C['text']};
}}
QMenu::item {{
    padding: 10px 30px 10px 30px;
    border-radius: 8px;
    min-width: 168px;
    font-size: 14px;
}}
QMenu::item:selected {{ background: rgba(255, 255, 255, 0.10); }}
QMenu::item:disabled {{ color: rgba(238,242,255,0.35); }}
QMenu::separator {{ height: 1px; background: rgba(255,255,255,0.10); margin: 5px 10px; }}
QMenu::indicator {{ width: 18px; height: 18px; margin-left: 6px; }}
"""
