using Avalonia.Interactivity;
using ClassIsland.Core.Abstractions.Controls;
using ClassIsland.Core.Attributes;
using ClassIsland.Core.Enums.SettingsWindow;
using DutyIsland.Plugin.Models;
using DutyIsland.Plugin.Services;

namespace DutyIsland.Plugin.Views.SettingsPages;

[SettingsPageInfo(
    "xiaowan.zhirianpai.dutyreminder.v2.settings",
    "值日提醒 V2",
    SettingsPageCategory.External)]
public partial class DutySettingsPage : SettingsPageBase
{
    public DutyPluginSettings Settings => Plugin.Current.Settings;

    public DutySettingsPage()
    {
        InitializeComponent();
        DataContext = Settings;
        DataPathText.Text = "当前读取：" + DutyDataReader.DataPath;
    }

    private void OnTestClick(object? sender, RoutedEventArgs e)
    {
        var ok = DutyNotificationProvider.TrySendTest();
        TestStatus.Text = ok
            ? "已发送测试提醒，请查看 ClassIsland 的提醒弹窗。"
            : "提醒服务尚未加载，请确认插件已启用后重试。";
    }
}