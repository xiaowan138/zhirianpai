using System.ComponentModel;
using System.Globalization;
using System.Runtime.CompilerServices;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace DutyIsland.Plugin.Models;

public sealed class DutyPluginSettings : INotifyPropertyChanged
{
    private bool _classroomReminderEnabled = true;
    private string _classroomReminderTimes = "";
    private bool _cleaningReminderEnabled = true;
    private string _cleaningReminderTimes = "";
    private bool _skipWeekends = true;

    public bool ClassroomReminderEnabled
    {
        get => _classroomReminderEnabled;
        set => Set(ref _classroomReminderEnabled, value);
    }

    /// <summary>
    /// 教室提醒时间，一行一个，也支持逗号分隔。
    /// </summary>
    public string ClassroomReminderTimes
    {
        get => _classroomReminderTimes;
        set
        {
            if (Set(ref _classroomReminderTimes, value ?? ""))
                ClearFiredKeys();
        }
    }

    public bool CleaningReminderEnabled
    {
        get => _cleaningReminderEnabled;
        set => Set(ref _cleaningReminderEnabled, value);
    }

    /// <summary>
    /// 清洁区提醒时间，一行一个，也支持逗号分隔。
    /// </summary>
    public string CleaningReminderTimes
    {
        get => _cleaningReminderTimes;
        set
        {
            if (Set(ref _cleaningReminderTimes, value ?? ""))
                ClearFiredKeys();
        }
    }

    public bool SkipWeekends
    {
        get => _skipWeekends;
        set => Set(ref _skipWeekends, value);
    }

    /// <summary>
    /// 今天已经提醒过的 "日期 HH:mm" 标记，避免同一天同一个时间重复提醒。
    /// </summary>
    public List<string> FiredReminderKeys { get; set; } = new();

    // 兼容旧版单时间设置
    [JsonPropertyName("ClassroomReminderTime")]
    [JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)]
    public string? LegacyClassroomReminderTime { get; set; }

    [JsonPropertyName("CleaningReminderTime")]
    [JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)]
    public string? LegacyCleaningReminderTime { get; set; }

    public event PropertyChangedEventHandler? PropertyChanged;

    private bool Set<T>(ref T field, T value, [CallerMemberName] string? name = null)
    {
        if (EqualityComparer<T>.Default.Equals(field, value))
            return false;
        field = value;
        PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(name));
        return true;
    }

    public static bool TryParseTime(string? text, out TimeSpan time)
    {
        time = default;
        if (string.IsNullOrWhiteSpace(text))
            return false;
        return DateTime.TryParseExact(
            text.Trim(),
            new[] { "H:mm", "HH:mm" },
            CultureInfo.InvariantCulture,
            DateTimeStyles.None,
            out var parsed) && (time = parsed.TimeOfDay) >= TimeSpan.Zero;
    }

    public static IReadOnlyList<TimeSpan> ParseTimes(string? text)
    {
        if (string.IsNullOrWhiteSpace(text))
            return Array.Empty<TimeSpan>();
        var normalized = text
            .Replace('，', ',')
            .Replace('；', ',')
            .Replace(';', ',');
        var times = new List<TimeSpan>();
        foreach (var part in normalized.Split(
                     new[] { '\r', '\n', '\t', ',', ' ' },
                     StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries))
        {
            if (TryParseTime(part, out var time) && !times.Contains(time))
                times.Add(time);
        }
        times.Sort();
        return times;
    }

    public bool IsFired(string key) =>
        FiredReminderKeys.Contains(key);

    public void MarkFired(IEnumerable<string> keys)
    {
        var today = DateTime.Now.ToString("yyyy-MM-dd");
        FiredReminderKeys.RemoveAll(k => !k.StartsWith(today, StringComparison.Ordinal));
        foreach (var key in keys)
            if (!FiredReminderKeys.Contains(key))
                FiredReminderKeys.Add(key);
        PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(nameof(FiredReminderKeys)));
    }

    private void ClearFiredKeys()
    {
        if (FiredReminderKeys.Count == 0)
            return;
        FiredReminderKeys.Clear();
        PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(nameof(FiredReminderKeys)));
    }

    public static DutyPluginSettings Load(string path)
    {
        try
        {
            if (File.Exists(path))
            {
                var json = File.ReadAllText(path);
                var settings = JsonSerializer.Deserialize<DutyPluginSettings>(json);
                if (settings is not null)
                    return settings.Normalize(applyDefaults: false);
            }
        }
        catch
        {
            // 配置损坏时使用默认值，不影响 ClassIsland 启动
        }
        return new DutyPluginSettings().Normalize(applyDefaults: true);
    }

    /// <param name="applyDefaults">
    /// 仅在首次安装（没有可读配置）时填入默认时间；已有配置里清空的时间要保留为空。
    /// </param>
    public DutyPluginSettings Normalize(bool applyDefaults)
    {
        if (string.IsNullOrWhiteSpace(ClassroomReminderTimes) &&
            !string.IsNullOrWhiteSpace(LegacyClassroomReminderTime))
            ClassroomReminderTimes = LegacyClassroomReminderTime!;
        if (string.IsNullOrWhiteSpace(CleaningReminderTimes) &&
            !string.IsNullOrWhiteSpace(LegacyCleaningReminderTime))
            CleaningReminderTimes = LegacyCleaningReminderTime!;
        LegacyClassroomReminderTime = null;
        LegacyCleaningReminderTime = null;
        if (applyDefaults)
        {
            if (string.IsNullOrWhiteSpace(ClassroomReminderTimes))
                ClassroomReminderTimes = "07:40";
            if (string.IsNullOrWhiteSpace(CleaningReminderTimes))
                CleaningReminderTimes = "16:20";
        }
        FiredReminderKeys ??= new List<string>();
        return this;
    }

    public void Save(string path)
    {
        try
        {
            var dir = Path.GetDirectoryName(path);
            if (!string.IsNullOrEmpty(dir))
                Directory.CreateDirectory(dir);
            var json = JsonSerializer.Serialize(this, new JsonSerializerOptions
            {
                WriteIndented = true,
                Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping,
            });
            File.WriteAllText(path, json);
        }
        catch
        {
            // 设置保存失败不应导致 ClassIsland 崩溃
        }
    }
}