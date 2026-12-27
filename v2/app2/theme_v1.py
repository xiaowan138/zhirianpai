# -*- coding: utf-8 -*-
"""主题配色与通用样式常量（方案 A · Fluent 管理台）

中性灰白画布 + 白色卡片 + 系统蓝 #0f6cbd，字体优先 Segoe UI / 微软雅黑。
这里的 `C` 是旧代码使用的一套兼容别名，实际值来自 `theme.FLUENT`。
"""
from PySide6.QtGui import QFont, QFontDatabase

from .theme import FLUENT

# 兼容旧字段名（bg / card / accent / text / sub / line / danger / ok / warn）
C = dict(FLUENT)

_FONT_CANDIDATES = ["Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei",
                    "PingFang SC", "Noto Sans CJK SC"]


def ui_font(size: float = 10, bold: bool = False) -> QFont:
    """返回一个可用中英文字体（探测不到字体库时直接用首选字体名，交给 Qt 兜底）"""
    families = QFontDatabase.families()
    if families:
        picked = [f for f in _FONT_CANDIDATES if f in families]
        f = QFont(picked[0]) if picked else QFont()
        if picked:
            f.setFamilies(picked)
    else:
        f = QFont()
        f.setFamilies(_FONT_CANDIDATES)
    f.setPointSizeF(size)
    f.setBold(bold)
    return f


def scale_font(base: float, factor: float, minimum: float = 8.0, maximum: float = 32.0) -> float:
    return max(minimum, min(maximum, base * factor))


# 浅色 Fluent 托盘 / 右键菜单（触屏项高 >= 40px）
MENU_QSS = f"""
QMenu {{
    background: #FFFFFF;
    border: 1px solid #D0D5DD;
    border-radius: 6px;
    padding: 6px;
    color: {C['text']};
}}
QMenu::item {{
    padding: 10px 30px 10px 30px;
    border-radius: 4px;
    min-width: 168px;
    font-size: 14px;
}}
QMenu::item:selected {{ background: {C['accent_soft']}; color: {C['accent_ink']}; }}
QMenu::item:disabled {{ color: #A6A6A6; }}
QMenu::separator {{ height: 1px; background: {C['line']}; margin: 5px 10px; }}
QMenu::indicator {{ width: 18px; height: 18px; margin-left: 6px; }}
"""
