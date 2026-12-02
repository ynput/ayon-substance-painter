from ayon_server.settings import BaseSettingsModel, SettingsField


def normal_map_format_enum():
    return [
        {"label": "DirectX", "value": "NormalMapFormat.DirectX"},
        {"label": "OpenGL", "value": "NormalMapFormat.OpenGL"},
    ]


def tangent_space_enum():
    return [
        {"label": "Per Fragment", "value": "TangentSpace.PerFragment"},
        {"label": "Per Vertex", "value": "TangentSpace.PerVertex"},
    ]


def uv_workflow_enum():
    return [
        {"label": "Default", "value": "ProjectWorkflow.Default"},
        {"label": "UV Tile", "value": "ProjectWorkflow.UVTile"},
        {"label": "Texture Set Per UV Tile",
         "value": "ProjectWorkflow.TextureSetPerUVTile"}
    ]


def document_resolution_enum():
    return [
        {"label": "128", "value": 128},
        {"label": "256", "value": 256},
        {"label": "512", "value": 512},
        {"label": "1024", "value": 1024},
        {"label": "2048", "value": 2048},
        {"label": "4096", "value": 4096}
    ]


def mesh_settings_enum():
    return [
        {"label": "None (Substance Painter default)", "value": "disabled"},
        {"label": "USD", "value": "usd"},
        {"label": "glTF", "value": "gltf"},
    ]


class UsdVariantModel(BaseSettingsModel):
    _layout = "compact"
    prim_path: str = SettingsField(
        "", title="Prim Path",
        description="Absolute primitive path, e.g. '/root/geo'.")
    set_name: str = SettingsField("", title="Variant Set")
    selection_name: str = SettingsField("", title="Variant Selection")


class UsdMeshSettingsModel(BaseSettingsModel):
    _layout = "expanded"
    scope_name: str = SettingsField(
        "/", title="Scope",
        description=("Absolute primitive path to load, e.g. '/root/geo'. "
                     "Use '/' to load the whole hierarchy."))
    variants: list[UsdVariantModel] = SettingsField(
        default_factory=list, title="Variants",
        description="Variants selected when importing the USD file.")
    subdivision_level: int = SettingsField(
        1, title="Subdivision Level",
        description=("Subdivision level applied to subdivision geometry. "
                     "Set to 0 to disable subdivision."))
    frame: int = SettingsField(
        0, title="Frame",
        description="Frame to import for animated USD files.")


class GltfMeshSettingsModel(BaseSettingsModel):
    _layout = "expanded"
    invert_normal_maps: bool = SettingsField(
        False, title="Invert Normal Maps",
        description="Invert normal maps when importing the glTF file.")


class NoMeshSettingsModel(BaseSettingsModel):
    _layout = "compact"


class ProjectTemplatesModel(BaseSettingsModel):
    _layout = "expanded"
    name: str = SettingsField("default", title="Template Name")
    default_texture_resolution: int = SettingsField(
        1024, enum_resolver=document_resolution_enum,
        title="Document Resolution",
        description=("Set texture resolution when "
                     "creating new project.")
    )
    import_cameras: bool = SettingsField(
        True, title="Import Cameras",
        description="Import cameras from the mesh file.")
    normal_map_format: str = SettingsField(
        "DirectX", enum_resolver=normal_map_format_enum,
        title="Normal Map Format",
        description=("Set normal map format when "
                     "creating new project.")
    )
    project_workflow: str = SettingsField(
        "Default", enum_resolver=uv_workflow_enum,
        title="UV Tile Settings",
        description=("Set UV workflow when "
                     "creating new project.")
    )
    tangent_space_mode: str = SettingsField(
        "PerFragment", enum_resolver=tangent_space_enum,
        title="Tangent Space",
        description=("An option to compute tangent space "
                     "when creating new project.")
    )
    preserve_strokes: bool = SettingsField(
        True, title="Preserve Strokes",
        description=("Preserve strokes positions on mesh.\n"
                     "(only relevant when loading into "
                     "existing project)")
    )
    mesh_settings_type: str = SettingsField(
        "disabled",
        title="Mesh Settings",
        description=("Format specific mesh settings applied when loading "
                     "a mesh. Only the settings of the matching file "
                     "format are used."),
        enum_resolver=mesh_settings_enum,
        conditionalEnum=True,
    )
    disabled: NoMeshSettingsModel = SettingsField(
        default_factory=NoMeshSettingsModel,
        title="None (Substance Painter default)",
    )
    usd: UsdMeshSettingsModel = SettingsField(
        default_factory=UsdMeshSettingsModel,
        title="USD Settings",
    )
    gltf: GltfMeshSettingsModel = SettingsField(
        default_factory=GltfMeshSettingsModel,
        title="glTF Settings",
    )


class ProjectTemplateSettingModel(BaseSettingsModel):
    project_templates: list[ProjectTemplatesModel] = SettingsField(
        default_factory=ProjectTemplatesModel,
        title="Project Templates"
    )


class LoadersModel(BaseSettingsModel):
    SubstanceLoadProjectMesh: ProjectTemplateSettingModel = SettingsField(
        default_factory=ProjectTemplateSettingModel,
        title="Load Mesh"
    )


def _default_mesh_settings():
    return {
        "mesh_settings_type": "disabled",
        "disabled": {},
        "usd": {
            "scope_name": "/",
            "variants": [],
            "subdivision_level": 1,
            "frame": 0,
        },
        "gltf": {
            "invert_normal_maps": False,
        },
    }


DEFAULT_LOADER_SETTINGS = {
    "SubstanceLoadProjectMesh": {
        "project_templates": [
            {
                "name": "2K(Default)",
                "default_texture_resolution": 2048,
                "import_cameras": True,
                "normal_map_format": "NormalMapFormat.DirectX",
                "project_workflow": "ProjectWorkflow.Default",
                "tangent_space_mode": "TangentSpace.PerFragment",
                "preserve_strokes": True,
                **_default_mesh_settings(),
            },
            {
                "name": "2K(UV tile)",
                "default_texture_resolution": 2048,
                "import_cameras": True,
                "normal_map_format": "NormalMapFormat.DirectX",
                "project_workflow": "ProjectWorkflow.UVTile",
                "tangent_space_mode": "TangentSpace.PerFragment",
                "preserve_strokes": True,
                **_default_mesh_settings(),
            },
            {
                "name": "4K(Custom)",
                "default_texture_resolution": 4096,
                "import_cameras": True,
                "normal_map_format": "NormalMapFormat.OpenGL",
                "project_workflow": "ProjectWorkflow.UVTile",
                "tangent_space_mode": "TangentSpace.PerFragment",
                "preserve_strokes": True,
                **_default_mesh_settings(),
            }
        ]
    }
}
