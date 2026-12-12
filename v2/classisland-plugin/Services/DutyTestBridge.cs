using System.Text.Json;

namespace DutyIsland.Plugin.Services;

public static class DutyTestBridge
{
    public static string RequestPath => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),
        "ClassDuty2", "classisland_test.json");

    public static string? ReadRequestId()
    {
        try
        {
            if (!File.Exists(RequestPath))
                return null;
            using var stream = new FileStream(
                RequestPath, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
            using var doc = JsonDocument.Parse(stream);
            var root = doc.RootElement;
            if (root.ValueKind != JsonValueKind.Object ||
                !root.TryGetProperty("id", out var idEl) ||
                idEl.ValueKind != JsonValueKind.String)
                return null;
            var id = idEl.GetString();
            if (string.IsNullOrWhiteSpace(id))
                return null;
            if (root.TryGetProperty("at", out var atEl) &&
                atEl.ValueKind == JsonValueKind.String &&
                DateTime.TryParse(atEl.GetString(), out var at))
            {
                // 只处理最近两分钟内的测试请求，避免插件重启后重放旧测试
                if (Math.Abs((DateTime.Now - at).TotalSeconds) > 120)
                    return null;
            }
            return id;
        }
        catch
        {
            return null;
        }
    }
}