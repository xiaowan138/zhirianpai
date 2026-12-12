using ClassIsland.Core.Abstractions;
using ClassIsland.Core.Attributes;
using ClassIsland.Core.Extensions.Registry;
using DutyIsland.Plugin.Models;
using DutyIsland.Plugin.Services;
using DutyIsland.Plugin.Views.SettingsPages;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;

namespace DutyIsland.Plugin;

[PluginEntrance]
public class Plugin : PluginBase
{
    public static Plugin Current { get; private set; } = null!;

    public DutyPluginSettings Settings { get; private set; } = new();

    public string SettingsPath { get; private set; } = "";

    public override void Initialize(HostBuilderContext context, IServiceCollection services)
    {
        Current = this;
        SettingsPath = Path.Combine(PluginConfigFolder, "Settings.json");
        Settings = DutyPluginSettings.Load(SettingsPath);
        Settings.PropertyChanged += (_, _) => Settings.Save(SettingsPath);

        services.AddSettingsPage<DutySettingsPage>();
        services.AddNotificationProvider<DutyNotificationProvider>();
    }
}