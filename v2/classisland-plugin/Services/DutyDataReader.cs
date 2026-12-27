using System.Text.Json;

namespace DutyIsland.Plugin.Services;

public sealed record DutyGroup(string Id, string Name, string Members)
{
    public string DisplayName =>
        string.IsNullOrWhiteSpace(Name) ? "未命名小组" : Name.Trim();

    public string MemberText
    {
        get
        {
            if (string.IsNullOrWhiteSpace(Members))
                return "未填写姓名";
            var normalized = Members
                .Replace('，', ',')
                .Replace('、', ',')
                .Replace('；', ',')
                .Replace(';', ',')
                .Replace('/', ',')
                .Replace('|', ',')
                .Replace('\n', ',')
                .Replace('\t', ',')
                .Replace(' ', ',');
            var names = normalized
                .Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries)
                .Where(x => x.Length > 0)
                .ToArray();
            return names.Length > 0 ? string.Join("、", names) : "未填写姓名";
        }
    }
}

public sealed class DutySnapshot
{
    public DutyGroup? Classroom { get; init; }
    public DutyGroup? Cleaning { get; init; }
    public bool Enabled { get; init; }
    public bool ShowCleaning { get; init; } = true;
    public bool ShowMembers { get; init; } = true;
    public DateTime LoadedAt { get; init; } = DateTime.Now;
}

public static class DutyDataReader
{
    private static DutySnapshot? _lastGood;

    public static string DataPath => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),
        "ClassDuty2", "data.json");

    public static DutySnapshot? Load(string? path = null)
    {
        path ??= DataPath;
        try
        {
            using var stream = new FileStream(
                path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
            using var doc = JsonDocument.Parse(stream);
            var snapshot = Parse(doc.RootElement);
            _lastGood = snapshot;
            return snapshot;
        }
        catch (IOException) when (File.Exists(path))
        {
            // 写入期间短暂读不到文件时，保留已有快照。
            return _lastGood;
        }
        catch
        {
            _lastGood = null;
            return null;
        }
    }

    private static DutySnapshot? Parse(JsonElement root)
    {
        if (root.ValueKind != JsonValueKind.Object)
            return null;
        if (!root.TryGetProperty("groups", out var groupsElement) ||
            groupsElement.ValueKind != JsonValueKind.Array)
            return null;

        var groups = ReadGroups(groupsElement);
        if (groups.Length == 0)
            return new DutySnapshot();

        var cleaningGroups = Array.Empty<DutyGroup>();
        if (root.TryGetProperty("q_groups", out var cleanElement) &&
            cleanElement.ValueKind == JsonValueKind.Array)
            cleaningGroups = ReadGroups(cleanElement);

        var settings = root.TryGetProperty("settings", out var s) &&
                       s.ValueKind == JsonValueKind.Object
            ? s
            : default;
        var showCleaning = settings.ValueKind == JsonValueKind.Object &&
                           settings.TryGetProperty("show_cleaning", out var showEl) &&
                           showEl.ValueKind is JsonValueKind.True or JsonValueKind.False
            ? showEl.GetBoolean()
            : true;
        var showClassroom = !showCleaning || settings.ValueKind != JsonValueKind.Object ||
                            !settings.TryGetProperty("show_classroom", out var classroomVisible) ||
                            classroomVisible.ValueKind != JsonValueKind.False;
        var groupMode = settings.ValueKind == JsonValueKind.Object &&
                        settings.TryGetProperty("group_mode", out var modeEl) &&
                        modeEl.ValueKind == JsonValueKind.String
            ? modeEl.GetString() ?? "shared"
            : "shared";
        var showMembers = settings.ValueKind == JsonValueKind.Object &&
                          settings.TryGetProperty("show_members", out var membersEl) &&
                          membersEl.ValueKind is JsonValueKind.True or JsonValueKind.False
            ? membersEl.GetBoolean()
            : true;

        var current = root.TryGetProperty("current", out var cur) &&
                      cur.ValueKind == JsonValueKind.Object ? cur : default;

        var classroomId = ReadString(current, "classroom");
        var sharedCleaningId = ReadString(current, "cleaning");

        DutyGroup Effective(string key, DutyGroup group)
        {
            if (root.TryGetProperty("temporary", out var temp) && temp.ValueKind == JsonValueKind.Object &&
                temp.TryGetProperty(key, out var list) && list.ValueKind == JsonValueKind.Object &&
                list.TryGetProperty(group.Id, out var value) && value.ValueKind == JsonValueKind.String)
                return group with { Members = value.GetString() ?? "" };
            return group;
        }
        var classroom = FindGroup(groups, classroomId) ?? groups[0];
        DutyGroup? cleaning = null;
        if (showCleaning)
        {
            var pool = groupMode == "separate" && cleaningGroups.Length > 0 ? cleaningGroups : groups;
            cleaning = FindGroup(pool, sharedCleaningId) ?? pool[0];
            if (pool.Length > 1 && settings.ValueKind == JsonValueKind.Object &&
                settings.TryGetProperty("cleaning_paired", out var paired) && paired.ValueKind == JsonValueKind.True)
            {
                var step = groupMode == "shared" && ReadString(settings, "cleaning_direction") == "reverse" ? -1 : 1;
                var second = pool[(Array.IndexOf(pool, cleaning) + step + pool.Length) % pool.Length];
                cleaning = new DutyGroup(cleaning.Id, $"{cleaning.DisplayName}、{second.DisplayName}",
                    $"{Effective("cleaning", cleaning).Members}、{Effective("cleaning", second).Members}");
            }
            else cleaning = Effective("cleaning", cleaning);
        }

        if (groups.Length > 1 && ReadString(settings, "layout") == "dual" &&
            ReadString(settings, "dual_mode") == "paired")
        {
            var second = groups[(Array.IndexOf(groups, classroom) + 1) % groups.Length];
            classroom = new DutyGroup(classroom.Id, $"{classroom.DisplayName}、{second.DisplayName}",
                $"{Effective("classroom", classroom).Members}、{Effective("classroom", second).Members}");
        }
        else classroom = Effective("classroom", classroom);

        return new DutySnapshot
        {
            Enabled = settings.ValueKind == JsonValueKind.Object &&
                      settings.TryGetProperty("remind_classisland", out var enabled) &&
                      enabled.ValueKind == JsonValueKind.True,
            Classroom = showClassroom ? classroom : null,
            Cleaning = cleaning,
            ShowCleaning = showCleaning,
            ShowMembers = showMembers,
        };
    }

    private static DutyGroup[] ReadGroups(JsonElement array)
    {
        var list = new List<DutyGroup>();
        foreach (var item in array.EnumerateArray())
        {
            if (item.ValueKind != JsonValueKind.Object)
                continue;
            var id = ReadString(item, "id");
            if (string.IsNullOrEmpty(id))
                continue;
            list.Add(new DutyGroup(
                id,
                ReadString(item, "name"),
                ReadString(item, "members")));
        }
        return list.ToArray();
    }

    private static DutyGroup? FindGroup(IReadOnlyList<DutyGroup> groups, string? id)
    {
        if (!string.IsNullOrEmpty(id))
        {
            foreach (var group in groups)
                if (group.Id == id)
                    return group;
        }
        return null;
    }

    private static string ReadString(JsonElement element, string name)
    {
        if (element.ValueKind != JsonValueKind.Object ||
            !element.TryGetProperty(name, out var value) ||
            value.ValueKind != JsonValueKind.String)
            return "";
        return value.GetString() ?? "";
    }
}
