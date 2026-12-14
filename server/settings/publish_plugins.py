from ayon_server.settings import BaseSettingsModel, SettingsField


class BasicEnabledModel(BaseSettingsModel):
    enabled: bool = SettingsField(False, title="Enabled")
    optional: bool = SettingsField(False, title="Optional")
    active: bool = SettingsField(False, title="Active")


class PublishersModel(BaseSettingsModel):
    ExtractMakeTX: BasicEnabledModel = SettingsField(
        default_factory=BasicEnabledModel,
        title="Extract Make TX",
    )


DEFAULT_PUBLISH_SETTINGS = {
    "ExtractMakeTX": {
        "enabled": True,
        "optional": True,
        "active": True,
    },
}
