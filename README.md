# 值日安排 V2.0.2

班级电脑上的桌面值日表，适用于 Windows 10 和 Windows 11 x64。老师或值日班长可手动换组，程序会记住当前排班。教室和清洁区可以一起显示，也可以只显示其中一项。

**[下载安装包](https://github.com/xiaowan138/zhirianpai/releases/download/v2.0.2/ClassDuty2-Setup-2.0.2-win-x64.exe)** · [免安装版](https://github.com/xiaowan138/zhirianpai/releases/download/v2.0.2/ClassDuty2-Portable-2.0.2-win-x64.exe) · [教程视频](https://github.com/xiaowan138/zhirianpai/releases/download/v2.0.1/ClassDuty2-Guide-2.0.1-zh-CN.mp4) · [全部文件及校验值](https://github.com/xiaowan138/zhirianpai/releases/tag/v2.0.2)

## V2.0.2 新功能

- 「设置 → 系统」默认并发测速 GitHub 和 7 条镜像线路，下载过慢或校验失败会尝试换线。可关闭镜像，仅使用 GitHub。版本信息和安装包 SHA-256 来自 GitHub。
- 「设置 → 外观」可预览并切换 12 款悬浮窗主题，调整不透明度、选择本地背景。
- 设置分为排班、悬浮窗、外观、提醒、助手、系统。上方教程录制于 V2.0.1，部分入口位置有变化。

![外观设置](v2/screenshots/settings-202.png)

## 选择显示范围

打开 **设置 → 悬浮窗 → 显示范围**。

| 只显示教室 | 只显示清洁区 | 教室和清洁区 |
|:---:|:---:|:---:|
| ![教室单组](v2/screenshots/classonly.png) | ![清洁区双组](v2/screenshots/cleanonly.png) | ![两边各两组](v2/screenshots/bothpairs.png) |

图中为示例名单。隐藏的一边暂停换组和提醒，重新显示时从原来的小组继续。

教室与清洁区可分别选择单组或双组值日。比如教室只要一组，清洁区需要两组，就将「教室值日显示」设为「只显示当前组」，再将「清洁区值日显示」设为「两组同时值日」。换组时教室前进一组，清洁区按设定方向前进两组。名单末尾会循环配对，只有一个小组时只显示一次。

## 开始使用

1. 安装后根据向导填写组数、粘贴名单、选择要显示的区域。也可在「小组管理」里批量分组。
2. 点击悬浮窗的 `⋯` 切换下一轮或打开设置。鼠标穿透锁定后，可单击托盘图标或按 `Ctrl+Alt+L` 解锁。
3. 需要到点通知时，可启用本机提醒或安装 [ClassIsland V2 提醒插件](https://github.com/xiaowan138/zhirianpai/releases/download/v2.0.2/DutyIsland.V2.Plugin.cipx)。在 V2 中启用插件提醒，再在 ClassIsland 设置时间。

**视频章节** · 01:57 清洁区双组 · 02:19 只显示清洁区 · 02:36 只显示教室 · 02:50 两边都排双组。

## 升级与隐私

V2 数据保存在 `%APPDATA%\ClassDuty2`。升级前建议先导出备份。V1 和 V2 可以并存，从 V1 迁移时请先在 V1 导出，再通过 V2 的「设置 → 排班」导入。名单和备份包含个人信息，请勿上传。

小值助手默认关闭，支持在线 API 和本机 Ollama。联网搜索单独开启。日常排班不依赖 AI 服务。

项目由 AI 辅助开发，可能存在 Bug。欢迎在 [Issues](https://github.com/xiaowan138/zhirianpai/issues) 反馈，附上版本、操作步骤和预期结果。请先遮挡学生姓名和密钥。

## 开发

V2 主程序位于 `v2/`，仓库根目录的 `app/` 和 `main.py` 保留 V1 实现。构建和测试步骤见 [V2 使用说明](v2/README.md)。另见 [V1 使用说明](README-V1.md) 和 [MIT 许可证](LICENSE)。
