using Avalonia.Threading;
using ClassIsland.Core.Abstractions.Services.NotificationProviders;
using ClassIsland.Core.Attributes;
using ClassIsland.Core.Models.Notification;
using DutyIsland.Plugin.Models;

namespace DutyIsland.Plugin.Services;

[NotificationProviderInfo(
    "5A93831A-A92B-47C7-8129-DA5E235A1E63",
    "值日提醒 V2",
    "\uE787",
    "在多个固定时间提醒教室/清洁区值日，读取「值日安排 V2」的数据。")]
public class DutyNotificationProvider : NotificationProviderBase
{
    private static readonly TimeSpan FireWindow = TimeSpan.FromMinutes(5);
    private static DutyNotificationProvider? _instance;
    private DispatcherTimer? _timer;
    private string? _lastTestId;

    public DutyNotificationProvider()
    {
        _instance = this;
        Dispatcher.UIThread.Post(() =>
        {
            _timer = new DispatcherTimer
            {
                Interval = TimeSpan.FromSeconds(5),
            };
            _timer.Tick += (_, _) => CheckReminders();
            _timer.Start();
            CheckReminders();
        });
    }

    private void CheckReminders()
    {
        try
        {
            CheckRemindersCore();
        }
        catch
        {
            // 插件提醒出错不能影响 ClassIsland 本体
        }
    }

    public static bool TrySendTest()
    {
        try
        {
            return _instance?.SendTest() == true;
        }
        catch
        {
            return false;
        }
    }

    private bool SendTest()
    {
        var snapshot = DutyDataReader.Load();
        var line = "未读取到值日数据，请确认「值日安排」已启动";
        if (snapshot is not null)
        {
            var parts = BuildDutyLines(snapshot);
            if (parts.Count > 0)
                line = string.Join(" ｜ ", parts);
        }
        line += "（测试）";
        ShowNotification(new NotificationRequest
        {
            MaskContent = NotificationContent.CreateTwoIconsMask("测试提醒 · 值日提醒 V2"),
            OverlayContent = NotificationContent.CreateSimpleTextContent(line),
        });
        return true;
    }

    private void CheckRemindersCore()
    {
        var plugin = Plugin.Current;
        if (plugin is null)
            return;
        var settings = plugin.Settings;
        var now = DateTime.Now;

        var testId = DutyTestBridge.ReadRequestId();
        if (!string.IsNullOrEmpty(testId) && testId != _lastTestId)
        {
            if (SendTest())
                _lastTestId = testId;
            return;
        }

        if (settings.SkipWeekends &&
            now.DayOfWeek is DayOfWeek.Saturday or DayOfWeek.Sunday)
            return;

        var snapshot = DutyDataReader.Load();
        if (snapshot?.Enabled != true)
            return;

        var today = now.ToString("yyyy-MM-dd");
        var due = new List<(TimeSpan Time, string Kind, string Key)>();
        AddDueTimes(settings, due, settings.ClassroomReminderEnabled,
            settings.ClassroomReminderTimes, "classroom", now, today);
        AddDueTimes(settings, due, settings.CleaningReminderEnabled,
            settings.CleaningReminderTimes, "cleaning", now, today);
        if (due.Count == 0)
            return;

        foreach (var group in due.GroupBy(x => x.Time).OrderBy(x => x.Key))
        {
            var parts = new List<string>();
            var firedKeys = new List<string>();
            if (group.Any(x => x.Kind == "classroom") && snapshot.Classroom is not null)
            {
                parts.Add(FormatClassroom(snapshot));
                firedKeys.AddRange(group.Where(x => x.Kind == "classroom").Select(x => x.Key));
            }
            if (group.Any(x => x.Kind == "cleaning") &&
                snapshot.ShowCleaning && snapshot.Cleaning is not null)
            {
                parts.Add(FormatCleaning(snapshot));
                firedKeys.AddRange(group.Where(x => x.Kind == "cleaning").Select(x => x.Key));
            }

            if (parts.Count == 0)
                continue;

            var title = parts.Count > 1
                ? "值日提醒"
                : parts[0].StartsWith("教室") ? "教室值日提醒" : "清洁区值日提醒";
            ShowNotification(new NotificationRequest
            {
                MaskContent = NotificationContent.CreateTwoIconsMask(title),
                OverlayContent = NotificationContent.CreateSimpleTextContent(
                    string.Join(" ｜ ", parts)),
            });
            settings.MarkFired(firedKeys);
        }
    }

    private static void AddDueTimes(
        DutyPluginSettings settings,
        List<(TimeSpan Time, string Kind, string Key)> due,
        bool enabled,
        string timesText,
        string kind,
        DateTime now,
        string today)
    {
        if (!enabled)
            return;
        foreach (var time in DutyPluginSettings.ParseTimes(timesText))
        {
            var key = $"{today} {time.ToString(@"hh\:mm")}";
            if (settings.IsFired(key))
                continue;
            var elapsed = now.TimeOfDay - time;
            if (elapsed >= TimeSpan.Zero && elapsed < FireWindow)
                due.Add((time, kind, key));
        }
    }

    private static List<string> BuildDutyLines(DutySnapshot snapshot)
    {
        var parts = new List<string>();
        if (snapshot.Classroom is not null)
            parts.Add(FormatClassroom(snapshot));
        if (snapshot.ShowCleaning && snapshot.Cleaning is not null)
            parts.Add(FormatCleaning(snapshot));
        return parts;
    }

    private static string FormatClassroom(DutySnapshot snapshot)
    {
        var members = snapshot.ShowMembers
            ? snapshot.Classroom!.MemberText
            : "姓名已隐藏";
        return $"教室值日：{snapshot.Classroom!.DisplayName} {members}";
    }

    private static string FormatCleaning(DutySnapshot snapshot)
    {
        var members = snapshot.ShowMembers
            ? snapshot.Cleaning!.MemberText
            : "姓名已隐藏";
        return $"清洁区：{snapshot.Cleaning!.DisplayName} {members}";
    }
}