import os

import substance_painter.project
import substance_painter.export
from ayon_core.pipeline import PublishError, publish
from ayon_substancepainter.api.lib import (
    get_missing_export_maps,
    set_layer_stack_opacity,
)


class ExtractTextures(publish.Extractor,
                      publish.ColormanagedPyblishPluginMixin):
    """Extract Textures using an output template config.

    Note:
        This Extractor assumes that `collect_textureset_images` has prepared
        the relevant export config and has also collected the individual image
        instances for publishing including its representation. That is why this
        particular Extractor doesn't specify representations to integrate.

    """

    label = "Extract Texture Set"
    hosts = ["substancepainter"]
    families = ["textureSet"]

    # Run before thumbnail extractors
    order = publish.Extractor.order - 0.1

    def process(self, instance):

        substance_painter.project.execute_when_not_busy(
            lambda: self._export_texture_set(instance)
        )

        # We'll insert the color space data for each image instance that we
        # added into this texture set. The collector couldn't do so because
        # some anatomy and other instance data needs to be collected prior
        context = instance.context
        for image_instance in instance:
            representation = next(iter(image_instance.data["representations"]))

            colorspace = image_instance.data.get("colorspace")
            if not colorspace:
                self.log.debug("No color space data present for instance: "
                               f"{image_instance}")
                continue

            self.set_representation_colorspace(representation,
                                               context=context,
                                               colorspace=colorspace)

        # The TextureSet instance should not be integrated. It generates no
        # output data. Instead the separated texture instances are generated
        # from it which themselves integrate into the database.
        instance.data["integrate"] = False

    def _export_texture_set(self, instance):
        """Export the texture set for the given instance.

        Args:
            instance (pyblish.api.Instance): The instance to export.

        Raises:
            PublishError: If the export fails.
        """
        config = instance.data["exportConfig"]
        creator_attrs = instance.data["creator_attributes"]
        export_channel = creator_attrs.get("exportChannel", [])
        node_ids = instance.data.get("selected_node_id", [])
        with set_layer_stack_opacity(node_ids, export_channel):
            result = substance_painter.export.export_project_textures(config)

            if result.status != substance_painter.export.ExportStatus.Success:
                raise PublishError(
                    "Failed to export texture set: {}".format(result.message)
                )

            # Log what files we generated
            generated_files = set()
            for (texture_set_name, stack_name), maps in (
                result.textures.items()
            ):
                # Log our texture outputs
                self.log.info(
                    f"Exported stack: {texture_set_name} {stack_name}"
                )
                for texture_map in maps:
                    self.log.info(f"Exported texture: {texture_map}")
                    generated_files.add(os.path.normpath(texture_map))

        if creator_attrs.get("allowSkippedMaps", True):
            for image_instance, missing in get_missing_export_maps(
                instance, generated_files
            ):
                for filepath in missing:
                    self.log.warning(f"Missing texture: {filepath}")
                self.log.warning(
                    f"Disabling texture instance: {image_instance}"
                )
                image_instance.data["active"] = False
                image_instance.data["publish"] = False
                image_instance.data["integrate"] = False
                representation = next(
                    iter(image_instance.data["representations"])
                )
                representation.setdefault("tags", []).append("delete")
