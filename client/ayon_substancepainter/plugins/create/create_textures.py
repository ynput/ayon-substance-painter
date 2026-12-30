# -*- coding: utf-8 -*-
"""Creator plugin for creating textures."""
from __future__ import annotations

from ayon_core.pipeline import CreatedInstance, Creator, CreatorError
from ayon_core.lib import (
    EnumDef,
    UILabelDef,
    NumberDef,
    BoolDef,
    AbstractAttrDef,
)

from ayon_substancepainter.api.pipeline import (
    get_instances,
    set_instance,
    set_instances,
    remove_instances,
)
from ayon_substancepainter.api.lib import (
    get_export_presets,
    get_resource_export_preset
)

import substance_painter
import substance_painter.project


class CreateTextures(Creator):
    """Create a texture set."""
    identifier = "io.openpype.creators.substancepainter.textureset"
    label = "Textures"
    product_base_type = "textureSet"
    product_type = product_base_type
    icon = "picture-o"

    default_variant = "Main"
    settings_category = "substancepainter"
    channel_mapping = []

    def create(self, product_name, instance_data, pre_create_data):
        if not substance_painter.project.is_open():
            raise CreatorError("Can't create a Texture Set instance without "
                               "an open project.")
        # Transfer settings from pre create to instance
        creator_attributes = instance_data.setdefault(
            "creator_attributes", dict())
        for key in [
            "review",
            "exportPresetUrl",
            "exportFileFormat",
            "exportSize",
            "exportPadding",
            "exportDilationDistance",
            "allowSkippedMaps",
            "exportChannel",
            "exportTextureSets",
            "flattenTextureSets"
        ]:
            if key in pre_create_data:
                creator_attributes[key] = pre_create_data[key]

        if pre_create_data.get("use_selection"):
            stack = substance_painter.textureset.get_active_stack()

            instance_data["selected_node_id"] = [
                node_number.uid() for node_number in
                substance_painter.layerstack.get_selected_nodes(stack)]

        # Define image product type
        # NOTE: Currently use product type of texture for image. If there is
        #   need to define different image product type in future it can be
        #   easily added as separate setting or enum.
        instance_data["image_product_type"] = (
            instance_data["productType"]
            if self.product_type_items
            else None
        )
        instance = self.create_instance_in_context(product_name,
                                                   instance_data)
        set_instance(
            instance_id=instance["instance_id"],
            instance_data=instance.data_to_store()
        )

    def collect_instances(self):
        # Prepare default value for image_product_type
        # - in case there is none then use first product type item
        #   otherwise 'image_product_type' will be None which will result in
        #   'image' product type.
        image_product_type = None
        if self.product_type_items:
            image_product_type = self.product_type_items[0].product_type

        for instance in get_instances():
            product_base_type = instance.get("productBaseType")
            if not product_base_type:
                product_base_type = instance.get("productType")

            if (
                instance.get("creator_identifier") == self.identifier
                or product_base_type == self.product_base_type
            ):
                # Fill image_product_type for instances created before this
                #   was added if not already set
                instance.setdefault("image_product_type", image_product_type)
                self.create_instance_in_context_from_existing(instance)

    def update_instances(self, update_list):
        instance_data_by_id = {}
        for instance, _changes in update_list:
            # Persist the data
            instance_id = instance.get("instance_id")
            instance_data = instance.data_to_store()
            instance_data_by_id[instance_id] = instance_data
        set_instances(instance_data_by_id, update=True)

    def remove_instances(self, instances):
        remove_instances([instance["instance_id"] for instance in instances])
        for instance in instances:
            self._remove_instance_from_context(instance)

    # Helper methods (this might get moved into Creator class)
    def create_instance_in_context(self, product_name, data):
        product_type = data.get("productType") or self.product_base_type
        instance = CreatedInstance(
            product_base_type=self.product_base_type,
            product_type=product_type,
            product_name=product_name,
            data=data,
            creator=self
        )
        self.create_context.creator_adds_instance(instance)
        return instance

    def create_instance_in_context_from_existing(self, data):
        instance = CreatedInstance.from_existing(data, self)
        self.create_context.creator_adds_instance(instance)
        return instance

    def register_callbacks(self):
        self.create_context.add_value_changed_callback(self.on_values_changed)

    def on_values_changed(self, event):
        """Update the channel list when the Output Template changes."""
        for instance_change in event["changes"]:
            instance = instance_change["instance"]
            if instance is None:
                # Change is on context
                continue

            if instance["creator_identifier"] != self.identifier:
                continue

            changes = instance_change["changes"]
            creator_changes = changes.get("creator_attributes", {})
            if "exportPresetUrl" not in creator_changes:
                continue

            attr_defs = self.get_attr_defs_for_instance(instance)
            instance.set_create_attr_defs(attr_defs)

    def get_attr_defs_for_instance(
        self,
        instance: CreatedInstance,
    ) -> list[AbstractAttrDef]:
        creator_attributes = instance.data["creator_attributes"]
        export_preset_url = creator_attributes.get("exportPresetUrl")
        return self.get_instance_attr_defs(export_preset_url)

    def get_export_channel_items(
        self,
        export_preset_url: str | None = None,
        export_presets: dict[str, str] | None = None,
    ) -> dict[str, str]:
        """Return the channels the Output Template exports.

        Built-in Output Templates are not resources, for those (or without
        a template) all channels from the settings are listed.
        """
        if self.channel_mapping:
            channel_labels = {
                item["value"]: item["name"]
                for item in self.channel_mapping
            }
        else:
            channel_labels = {
                "BaseColor": "Base Color",
                "Metallic": "Metallic",
                "Roughness": "Roughness",
                "SpecularEdgeColor": "Specular Edge Color",
                "Emissive": "Emissive",
                "Opacity": "Opacity",
                "Displacement": "Displacement",
                "Glossiness": "Glossiness",
                "Anisotropylevel": "Anisotropy Level",
                "AO": "Ambient Occlusion",
                "Anisotropyangle": "Anisotropy Angle",
                "Transmissive": "Transmissive",
                "Reflection": "Reflection",
                "Diffuse": "Diffuse",
                "Ior": "Index of Refraction",
                "Specularlevel": "Specular Level",
                "BlendingMask": "Blending Mask",
                "Translucency": "Translucency",
                "Scattering": "Scattering",
                "ScatterColor": "Scatter Color",
                "SheenOpacity": "Sheen Opacity",
                "SheenRoughness": "Sheen Roughness",
                "SheenColor": "Sheen Color",
                "CoatOpacity": "Coat Opacity",
                "CoatColor": "Coat Color",
                "CoatRoughness": "Coat Roughness",
                "CoatSpecularLevel": "Coat Specular Level",
                "CoatNormal": "Coat Normal",
            }

        preset = None
        if export_preset_url:
            preset = get_resource_export_preset(
                export_preset_url, export_presets=export_presets
            )

        # no preset -> use all channels from settings
        if preset is None:
            return channel_labels

        # Substance stores the channel names in lowercase
        labels_by_lower_name = {
            name.lower(): label for name, label in channel_labels.items()
        }

        items = {}
        for output_map in preset.list_output_maps():
            for channel in output_map.get("channels", []):
                name = channel.get("srcMapName")
                if name:
                    items[name] = labels_by_lower_name.get(name.lower(), name)
        return items

    def get_instance_attr_defs(
        self,
        export_preset_url: str | None = None,
    ) -> list[AbstractAttrDef]:
        export_presets = get_export_presets()
        export_channel_enum = self.get_export_channel_items(
            export_preset_url, export_presets=export_presets
        )
        export_texture_set_enum = {
            texture_set.name(): texture_set.name()
            for texture_set in substance_painter.textureset.all_texture_sets()
        }

        return [
            BoolDef("review",
                    label="Review",
                    tooltip="Mark as reviewable",
                    default=True),
            BoolDef("flattenTextureSets",
                    label="Flatten Texture Sets As One Texture Output",
                    tooltip="Export multiple texture set(s) "
                            "as one Texture Output",
                    default=False),
            EnumDef("exportTextureSets",
                    items=export_texture_set_enum,
                    multiselection=True,
                    default=None,
                    label="Export Texture Set(s)",
                    tooltip="Choose the texture set(s) which "
                            "you want to export. If no sets are "
                            "selected then all texture sets "
                            "will be exported."),
            EnumDef("exportPresetUrl",
                    items=export_presets,
                    label="Output Template",
            ),
            EnumDef("exportChannel",
                    items=export_channel_enum,
                    multiselection=True,
                    default=None,
                    label="Export Channel(s)",
                    tooltip="Choose the channel which you "
                            "want to solely export. The value "
                            "is 'None' by default which exports "
                            "all channels. Lists the channels "
                            "of the Output Template."),
            BoolDef("allowSkippedMaps",
                    label="Allow Skipped Output Maps",
                    tooltip="When enabled this allows the publish to ignore "
                            "output maps in the used output template if one "
                            "or more maps are skipped due to the required "
                            "channels not being present in the current file.",
                    default=True),
            EnumDef("exportFileFormat",
                    items={
                        None: "Based on output template",
                        # TODO: Get available extensions from substance API
                        "bmp": "bmp",
                        "ico": "ico",
                        "jpeg": "jpeg",
                        "jng": "jng",
                        "pbm": "pbm",
                        "pgm": "pgm",
                        "png": "png",
                        "ppm": "ppm",
                        "tga": "targa",
                        "tif": "tiff",
                        "wap": "wap",
                        "wbmp": "wbmp",
                        "xpm": "xpm",
                        "gif": "gif",
                        "hdr": "hdr",
                        "exr": "exr",
                        "j2k": "j2k",
                        "jp2": "jp2",
                        "pfm": "pfm",
                        "webp": "webp",
                        # TODO: Unsure why jxr format fails to export
                        # "jxr": "jpeg-xr",
                        # TODO: File formats that combine the exported textures
                        #   like psd are not correctly supported due to
                        #   publishing only a single file
                        # "psd": "psd",
                        # "sbsar": "sbsar",
                    },
                    default=None,
                    label="File type"),
            EnumDef("exportSize",
                    items={
                        None: "Based on each Texture Set's size",
                        #  The key is size of the texture file in log2.
                        #  (i.e. 10 means 2^10 = 1024)
                        7: "128",
                        8: "256",
                        9: "512",
                        10: "1024",
                        11: "2048",
                        12: "4096",
                        13: "8192"
                    },
                    default=None,
                    label="Size"),
            EnumDef("exportPadding",
                    items={
                        "passthrough": "No padding (passthrough)",
                        "infinite": "Dilation infinite",
                        "transparent": "Dilation + transparent",
                        "color": "Dilation + default background color",
                        "diffusion": "Dilation + diffusion"
                    },
                    default="infinite",
                    label="Padding"),
            NumberDef("exportDilationDistance",
                      minimum=0,
                      maximum=256,
                      decimals=0,
                      default=16,
                      label="Dilation Distance"),
            UILabelDef("*only used with 'Dilation + transparent', "
                       "'Dilation + default background color' or "
                       "'Dilation + diffusion' padding"),
        ]

    def get_pre_create_attr_defs(self):

        if not substance_painter.project.is_open():
            return [
                UILabelDef(
                    label="Please open a Substance Painter project first.",
                )
            ]

        # Use same attributes as for instance attributes
        attr_defs = []
        if  substance_painter.application.version_info()[0] >= 10:
            attr_defs.append(
                BoolDef("use_selection", label="Use selection",
                        tooltip="Select Layer Stack(s) for exporting")
            )
        return attr_defs + self.get_instance_attr_defs()
