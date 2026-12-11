import copy
import os

from qtpy import QtWidgets, QtCore
from ayon_core.pipeline import (
    load,
    get_representation_path,
)
from ayon_core.pipeline.load import LoadError
from ayon_substancepainter.api.pipeline import (
    imprint_container,
    set_container_metadata,
    remove_container_metadata
)

import substance_painter.project


USD_EXTENSIONS = {"usd", "usda", "usdc"}
GLTF_EXTENSIONS = {"gltf", "glb"}
MESH_SETTINGS_TYPES = {"usd", "gltf"}


def _convert(substance_attr):
    """Return Substance Painter Python API Project attribute from string.

    This converts a string like "ProjectWorkflow.Default" to for example
    the Substance Painter Python API equivalent object, like:
        `substance_painter.project.ProjectWorkflow.Default`

    Args:
        substance_attr (str): The `substance_painter.project` attribute,
            for example "ProjectWorkflow.Default"

    Returns:
        Any: Substance Python API object of the project attribute.

    Raises:
        ValueError: If attribute does not exist on the
            `substance_painter.project` python api.
    """
    root = substance_painter.project
    for attr in substance_attr.split("."):
        root = getattr(root, attr, None)
        if root is None:
            raise ValueError(
                "Substance Painter project attribute"
                f" does not exist: {substance_attr}")

    return root


def get_mesh_settings_type(filepath):
    """Return mesh settings type based on the mesh file extension.

    Args:
        filepath (str): Path to the mesh file.

    Returns:
        str | None: "usd", "gltf" or None for unsupported formats.
    """
    extension = os.path.splitext(filepath or "")[1].lower().lstrip(".")
    if extension in USD_EXTENSIONS:
        return "usd"
    if extension in GLTF_EXTENSIONS:
        return "gltf"
    return None


def get_template_by_name(name: str, templates: list[dict]) -> dict:
    return next(
        template for template in templates
        if template["name"] == name
    )


def create_mesh_settings(mesh_settings_type, mesh_settings_data):
    """Create Substance Painter mesh settings from a settings dict.

    Args:
        mesh_settings_type (str): "usd" or "gltf".
        mesh_settings_data (dict): Serialized mesh settings.

    Returns:
        UsdSettings | GltfSettings | None: Substance Painter mesh settings.

    Raises:
        LoadError: If the current Substance Painter version does not
            support the requested mesh settings.
    """
    if mesh_settings_type == "usd":
        usd_settings_cls = getattr(
            substance_painter.project, "UsdSettings", None)
        if usd_settings_cls is None:
            raise LoadError(
                "This version of Substance Painter does not support USD "
                "mesh settings."
            )

        variants = []
        for variant in mesh_settings_data.get("variants") or []:
            prim_path = variant.get("prim_path")
            set_name = variant.get("set_name")
            selection_name = variant.get("selection_name")
            if not prim_path or not set_name or not selection_name:
                continue
            variants.append({
                "primPath": prim_path,
                "setName": set_name,
                "selectionName": selection_name,
            })

        return usd_settings_cls(
            scope_name=mesh_settings_data.get("scope_name") or "/",
            variants=variants or None,
            subdivision_level=int(
                mesh_settings_data.get("subdivision_level", 1)),
            frame=int(mesh_settings_data.get("frame", 0)),
        )

    if mesh_settings_type == "gltf":
        gltf_settings_cls = getattr(
            substance_painter.project, "GltfSettings", None)
        if gltf_settings_cls is None:
            raise LoadError(
                "This version of Substance Painter does not support glTF "
                "mesh settings."
            )
        return gltf_settings_cls(
            invert_normal_maps=bool(
                mesh_settings_data.get("invert_normal_maps", False))
        )

    return None


class SubstanceProjectConfigurationWindow(QtWidgets.QDialog):
    """Dialog to configure the Substance Painter project when loading a mesh.

    Format specific (USD/glTF) settings are only shown when the loaded mesh
    is of that format and the selected project template enables them.
    """
    def __init__(self, project_templates, mesh_settings_type=None):
        super(SubstanceProjectConfigurationWindow, self).__init__()
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.FramelessWindowHint)

        self.configuration = None
        self.project_templates = self._prioritize_templates(
            project_templates, mesh_settings_type)
        self.template_names = [template["name"] for template
                               in self.project_templates]
        self.mesh_settings_type = mesh_settings_type

        self.widgets = {
            "label": QtWidgets.QLabel(
                "Select your template for project configuration"),
            "template_options": QtWidgets.QComboBox(),
            "import_cameras": QtWidgets.QCheckBox("Import Cameras"),
            "preserve_strokes": QtWidgets.QCheckBox("Preserve Strokes"),
            "clickbox": QtWidgets.QWidget(),
            "combobox": QtWidgets.QWidget(),
            "usd_settings": QtWidgets.QGroupBox("USD Settings"),
            "usd_scope_name": QtWidgets.QLineEdit(),
            "usd_subdivision_level": QtWidgets.QSpinBox(),
            "usd_frame": QtWidgets.QSpinBox(),
            "usd_variants": QtWidgets.QLabel(),
            "gltf_settings": QtWidgets.QGroupBox("glTF Settings"),
            "gltf_invert_normal_maps": QtWidgets.QCheckBox(
                "Invert Normal Maps"),
            "mesh_settings_combo": QtWidgets.QComboBox(),
            "buttons": QtWidgets.QDialogButtonBox(
                QtWidgets.QDialogButtonBox.Ok
                | QtWidgets.QDialogButtonBox.Cancel)
        }

        self.widgets["template_options"].addItems(self.template_names)
        self._populate_mesh_settings_types(self.mesh_settings_type)

        self.widgets["usd_subdivision_level"].setRange(0, 10)
        self.widgets["usd_frame"].setRange(0, 1000000)
        self.widgets["usd_variants"].setWordWrap(True)

        template_name = self.widgets["template_options"].currentText()
        self._update_to_match_template(template_name)

        # Build clickboxes
        layout = QtWidgets.QHBoxLayout(self.widgets["clickbox"])
        layout.addWidget(self.widgets["import_cameras"])
        layout.addWidget(self.widgets["preserve_strokes"])
        # Build combobox
        layout = QtWidgets.QHBoxLayout(self.widgets["combobox"])
        layout.addWidget(self.widgets["template_options"])
        layout.addWidget(QtWidgets.QLabel("Mesh Settings:"))
        layout.addWidget(self.widgets["mesh_settings_combo"])
        # Build USD settings
        layout = QtWidgets.QFormLayout(self.widgets["usd_settings"])
        layout.addRow("Scope", self.widgets["usd_scope_name"])
        layout.addRow("Subdivision Level",
                      self.widgets["usd_subdivision_level"])
        layout.addRow("Frame", self.widgets["usd_frame"])
        layout.addRow("Variants", self.widgets["usd_variants"])
        # Build glTF settings
        layout = QtWidgets.QFormLayout(self.widgets["gltf_settings"])
        layout.addRow(self.widgets["gltf_invert_normal_maps"])
        # Build layout.
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self.widgets["label"])
        layout.addWidget(self.widgets["combobox"])
        layout.addWidget(self.widgets["clickbox"])
        layout.addWidget(self.widgets["usd_settings"])
        layout.addWidget(self.widgets["gltf_settings"])
        layout.addWidget(self.widgets["buttons"])

        self.widgets["template_options"].currentTextChanged.connect(
            self._update_to_match_template)
        self.widgets["mesh_settings_combo"].currentIndexChanged.connect(
            self._update_mesh_settings_visibility)
        self.widgets["buttons"].accepted.connect(self.on_accept)
        self.widgets["buttons"].rejected.connect(self.on_reject)

    def on_accept(self):
        self.configuration = self.get_project_configuration()
        self.close()

    def on_reject(self):
        self.close()

    @staticmethod
    def _prioritize_templates(project_templates, mesh_settings_type):
        """Put templates enabling the loaded format's settings first.

        Applies to USD and glTF meshes. The list is stably sorted by whether
        the template's ``mesh_settings_type`` matches the loaded mesh format,
        so the order configured in the addon settings is kept within each
        group.
        """
        templates = list(project_templates)
        if mesh_settings_type not in MESH_SETTINGS_TYPES:
            return templates
        return sorted(
            templates,
            key=lambda template: (
                template.get("mesh_settings_type") != mesh_settings_type
            ),
        )

    def _update_to_match_template(self, template_name):
        template = get_template_by_name(template_name, self.project_templates)
        self.widgets["import_cameras"].setChecked(template["import_cameras"])
        self.widgets["preserve_strokes"].setChecked(
            template["preserve_strokes"])

        usd_settings = template.get("usd") or {}
        self.widgets["usd_scope_name"].setText(
            usd_settings.get("scope_name") or "/")
        self.widgets["usd_subdivision_level"].setValue(
            int(usd_settings.get("subdivision_level", 1)))
        self.widgets["usd_frame"].setValue(
            int(usd_settings.get("frame", 0)))
        self.widgets["usd_variants"].setText(
            self._format_usd_variants(usd_settings.get("variants") or []))

        gltf_settings = template.get("gltf") or {}
        self.widgets["gltf_invert_normal_maps"].setChecked(
            bool(gltf_settings.get("invert_normal_maps", False)))

        # Default the mesh settings selector to the template's choice, when
        # that format is applicable to the loaded mesh.
        configured_type = template.get("mesh_settings_type", "disabled")
        index = 0
        if configured_type in MESH_SETTINGS_TYPES:
            found = self.widgets["mesh_settings_combo"].findData(
                configured_type)
            if found >= 0:
                index = found
        self.widgets["mesh_settings_combo"].setCurrentIndex(index)
        self._update_mesh_settings_visibility()

    def _populate_mesh_settings_types(self, mesh_settings_type):
        """Fill the mesh settings selector with the applicable formats.

        Only formats supported by the loaded mesh are offered so the dialog
        can not create settings that Substance Painter would reject.
        """
        combo = self.widgets["mesh_settings_combo"]
        combo.blockSignals(True)
        combo.clear()
        combo.addItem("None (Substance Painter default)", None)
        if mesh_settings_type == "usd":
            combo.addItem("USD", "usd")
        elif mesh_settings_type == "gltf":
            combo.addItem("glTF", "gltf")
        combo.blockSignals(False)
        combo.setEnabled(combo.count() > 1)

    def _update_mesh_settings_visibility(self, *_args):
        """Show the settings group of the selected mesh settings format."""
        mesh_settings_type = self.widgets["mesh_settings_combo"].currentData()
        self.widgets["usd_settings"].setVisible(
            mesh_settings_type == "usd")
        self.widgets["gltf_settings"].setVisible(
            mesh_settings_type == "gltf")
        self.adjustSize()

    @staticmethod
    def _format_usd_variants(variants):
        if not variants:
            return "No variants configured"
        return "; ".join(
            "{prim_path}: {set_name}={selection_name}".format(
                prim_path=variant.get("prim_path", ""),
                set_name=variant.get("set_name", ""),
                selection_name=variant.get("selection_name", ""),
            )
            for variant in variants
        )

    def get_project_configuration(self):
        templates = self.project_templates
        template_name = self.widgets["template_options"].currentText()
        template = get_template_by_name(template_name, templates)
        template = copy.deepcopy(template)  # do not edit the original

        settings = {
            "import_cameras": self.widgets["import_cameras"].isChecked(),
            "normal_map_format": _convert(template["normal_map_format"]),
            "project_workflow": _convert(template["project_workflow"]),
            "tangent_space_mode": _convert(template["tangent_space_mode"]),
            "default_texture_resolution":
                template["default_texture_resolution"],
        }

        mesh_settings_type = (
            self.widgets["mesh_settings_combo"].currentData()
        )
        mesh_settings_data = None
        if mesh_settings_type == "usd":
            mesh_settings_data = {
                "scope_name": (
                    self.widgets["usd_scope_name"].text().strip()
                    or "/"
                ),
                "subdivision_level":
                    self.widgets["usd_subdivision_level"].value(),
                "frame": self.widgets["usd_frame"].value(),
                "variants": copy.deepcopy(
                    (template.get("usd") or {}).get("variants") or []
                ),
            }
        elif mesh_settings_type == "gltf":
            mesh_settings_data = {
                "invert_normal_maps":
                    self.widgets["gltf_invert_normal_maps"].isChecked(),
            }
        else:
            mesh_settings_type = None

        return {
            "name": template_name,
            "settings": settings,
            "preserve_strokes": (
                self.widgets["preserve_strokes"].isChecked()
            ),
            "mesh_settings_type": mesh_settings_type,
            "mesh_settings": mesh_settings_data,
        }

    @classmethod
    def prompt(cls, templates, mesh_settings_type=None):
        dialog = cls(templates, mesh_settings_type)
        dialog.exec_()
        configuration = dialog.configuration
        dialog.deleteLater()
        return configuration


class SubstanceLoadProjectMesh(load.LoaderPlugin):
    """Load mesh for project"""

    product_base_types = {"*"}
    product_types = product_base_types
    representations = {"*"}
    extensions = {"abc", "fbx", "obj", "gltf", "glb", "usd", "usda", "usdc"}

    label = "Load mesh"
    order = -10
    icon = "code-fork"
    color = "orange"

    # Defined via settings
    project_templates = []

    @staticmethod
    def _get_mesh_settings(configuration):
        mesh_settings_type = configuration.get("mesh_settings_type")
        if not mesh_settings_type:
            return None
        return create_mesh_settings(
            mesh_settings_type,
            configuration.get("mesh_settings") or {},
        )

    def load(self, context, name, namespace, options=None):

        # Resolve the mesh path before prompting so the configuration dialog
        # can show only the settings relevant to the loaded file format.
        path = self.filepath_from_context(context)
        mesh_settings_type = get_mesh_settings_type(path)

        # Get user inputs
        result = SubstanceProjectConfigurationWindow.prompt(
            self.project_templates, mesh_settings_type)
        if not result:
            # cancelling loader action
            return

        mesh_settings = self._get_mesh_settings(result)
        settings_kwargs = dict(result["settings"])
        if mesh_settings is not None:
            settings_kwargs["mesh_settings"] = mesh_settings

        if not substance_painter.project.is_open():
            # Allow to 'initialize' a new project
            sp_settings = substance_painter.project.Settings(**settings_kwargs)
            substance_painter.project.create(
                mesh_file_path=path, settings=sp_settings
            )
        else:
            # Reload the mesh
            reload_kwargs = {
                "import_cameras": result["settings"]["import_cameras"],
                "preserve_strokes": result["preserve_strokes"],
            }
            if mesh_settings is not None:
                reload_kwargs["mesh_settings"] = mesh_settings

            settings = substance_painter.project.MeshReloadingSettings(
                **reload_kwargs)

            def on_mesh_reload(status: substance_painter.project.ReloadMeshStatus):  # noqa
                if status == substance_painter.project.ReloadMeshStatus.SUCCESS:  # noqa
                    self.log.info("Reload succeeded")
                else:
                    raise LoadError("Reload of mesh failed")

            substance_painter.project.reload_mesh(path,
                                                  settings,
                                                  on_mesh_reload)

        # Store container
        container = {}
        project_mesh_object_name = "_ProjectMesh_"
        imprint_container(container,
                          name=project_mesh_object_name,
                          namespace=project_mesh_object_name,
                          context=context,
                          loader=self)

        # We want store some options for updating to keep consistent behavior
        # from the user's original choice. We don't store 'preserve_strokes'
        # as we always preserve strokes on updates.
        container["options"] = {
            "import_cameras": result["settings"]["import_cameras"],
            "mesh_settings_type": result["mesh_settings_type"],
            "mesh_settings": result["mesh_settings"],
        }

        set_container_metadata(project_mesh_object_name, container)

    def switch(self, container, context):
        self.update(container, context)

    def update(self, container, context):
        repre_entity = context["representation"]

        path = get_representation_path(repre_entity)

        # Reload the mesh
        container_options = container.get("options", {})
        reload_kwargs = {
            "import_cameras": container_options.get("import_cameras", True),
            "preserve_strokes": True,
        }
        mesh_settings = self._get_mesh_settings(container_options)
        if mesh_settings is not None:
            reload_kwargs["mesh_settings"] = mesh_settings

        settings = substance_painter.project.MeshReloadingSettings(
            **reload_kwargs)

        def on_mesh_reload(status: substance_painter.project.ReloadMeshStatus):
            if status == substance_painter.project.ReloadMeshStatus.SUCCESS:
                self.log.info("Reload succeeded")
            else:
                raise LoadError("Reload of mesh failed")

        substance_painter.project.reload_mesh(path, settings, on_mesh_reload)

        # Update container representation
        object_name = container["objectName"]
        update_data = {
            "representation": repre_entity["id"],
            "project_name": context["project"]["name"]
        }
        set_container_metadata(object_name, update_data, update=True)

    def remove(self, container):

        # Remove OpenPype related settings about what model was loaded
        # or close the project?
        # TODO: This is likely best 'hidden' away to the user because
        #       this will leave the project's mesh unmanaged.
        remove_container_metadata(container["objectName"])
