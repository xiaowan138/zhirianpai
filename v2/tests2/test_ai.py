# -*- coding: utf-8 -*-
"""AI 助手自测：形象绘制、后端选择、开关、提示词、错误处理、聊天窗"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QEventLoop, QTimer
from unittest.mock import patch
from PySide6.QtWidgets import QApplication

from app2 import ai_assistant as AI
from app2.data import Store, default_state

FAILED = []


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILED.append(name)


def fresh() -> Store:
    fd, p = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    os.remove(p)
    st = Store(p)
    st.state = default_state()
    st.save()
    return st


app = QApplication(sys.argv[:1])

print("== 形象绘制 ==")
for mood in AI.MOODS:
    pm = AI.draw_avatar(86, mood)
    check(f"{mood} 画出来了", not pm.isNull() and pm.width() == 86, pm.size())
pm1 = AI.draw_avatar(86, "calm")
pm2 = AI.draw_avatar(86, "happy")
check("不同心情图像不同", pm1.toImage() != pm2.toImage())
check("心情列表有 4 种", len(AI.MOODS) == 4, AI.MOODS)

print("== 后端选择 ==")
st = fresh()
st.set_setting("ai_provider", "openai", notify=False)
check("默认是在线后端", isinstance(AI.make_backend(st), AI.OpenAIBackend))
st.set_setting("ai_provider", "ollama", notify=False)
check("可切到本地后端", isinstance(AI.make_backend(st), AI.OllamaBackend))
st.set_setting("ai_provider", "lmstudio", notify=False)
check("lmstudio 也走本地", isinstance(AI.make_backend(st), AI.OllamaBackend))

print("== 配置齐全判断 ==")
st2 = fresh()
be = AI.make_backend(st2)
check("空配置不算配好", not be.configured)
st2.set_setting("ai_endpoint", "https://api.deepseek.com/v1", notify=False)
st2.set_setting("ai_model", "deepseek-chat", notify=False)
check("填地址+模型后算配好", AI.make_backend(st2).configured)

print("== 开关 ==")
st3 = fresh()
a = AI.Assistant(st3)
check("默认关闭", not a.enabled)
check("关闭时问候为空", a.greeting() == "", a.greeting())
st3.set_setting("ai_enabled", True, notify=False)
check("打开后可用", a.enabled)
g = a.greeting()
check("问候提到组名", "第1组" in g, g)

print("== 系统提示词 ==")
prompt = AI.build_system_prompt(st3)
check("含日期", "今天" in prompt)
check("名单和自定义组名不进入模型提示", "第1组" not in prompt and "张三" not in prompt)
check("含换组间隔", "距上次换组" in prompt)
check("提示词里没有把它自己写成助手模板",
      "作为一个AI" not in prompt.split("不要用")[1].split("」")[1],
      prompt[-60:])

print("== 未配置时的回应 ==")
st4 = fresh()
st4.set_setting("ai_enabled", True, notify=False)
a4 = AI.Assistant(st4)
got = []
a4.ask_async("下一组是谁", lambda ok, t: got.append((ok, t)))
for _ in range(20):
    app.processEvents()
    if got:
        break
check("未配置会提示去设置", got and got[0][0] is False and "配置" in got[0][1], got)

print("== 关闭时的回应 ==")
st5 = fresh()
a5 = AI.Assistant(st5)
got2 = []
a5.ask_async("随便问问", lambda ok, t: got2.append((ok, t)))
app.processEvents()
check("关闭时不发请求直接拒绝", got2 and "关闭" in got2[0][1], got2)

print("== 错误处理 ==")
st6 = fresh()
st6.set_setting("ai_endpoint", "http://127.0.0.1:9/v1", notify=False)
st6.set_setting("ai_model", "x", notify=False)
be6 = AI.make_backend(st6)
ok, msg = be6.ask([{"role": "user", "content": "hi"}])
check("连不上时不抛异常", ok is False, (ok, msg))
check("给出人话提示", "连不上" in msg or "网络" in msg, msg)

print("== 后台模型回复 ==")
loop = QEventLoop()
received = []
main_thread = threading.get_ident()

def on_reply(ok, message):
    received.append((ok, message, threading.get_ident()))
    loop.quit()

st2.set_setting("ai_enabled", True, notify=False)
worker = AI.Assistant(st2)
with patch.object(AI.OpenAIBackend, "ask", return_value=(True, "模拟回复")):
    worker.ask_async("测试", on_reply)
    QTimer.singleShot(2000, loop.quit)
    loop.exec()
check("后台回复在界面线程送达", received == [(True, "模拟回复", main_thread)], received)

print("== 聊天窗 ==")
st7 = fresh()
st7.set_setting("ai_enabled", True, notify=False)
dlg = AI.AssistantDialog(st7)
check("有形象区", dlg.avatar.width() == 86, dlg.avatar.width())
check("有气泡", hasattr(dlg, "lb_speech"))
check("有关闭时禁用提示", "第1组" in dlg.lb_speech.text(), dlg.lb_speech.text())
dlg.avatar.mousePressEvent(type("E", (), {})())
check("点形象会换表情", dlg.avatar.mood() != "calm", dlg.avatar.mood())
dlg.close()
del dlg, a, a4, a5, worker

print()
if FAILED:
    print(f"失败 {len(FAILED)} 项: {FAILED}")
    sys.exit(1)
print("AI 助手测试全部通过 ✓")