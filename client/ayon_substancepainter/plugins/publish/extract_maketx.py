import copy
import os
from typing import TYPE_CHECKING

from ayon_core.pipeline import PublishError, publish
from ayon_core.lib import (
    ToolNotFoundError,
    get_oiio_tool_args,
    run_subprocess,
)
from ayon_core.pipeline.colorspace import (
    get_ocio_config_colorspaces
)

if TYPE_CHECKING:
    from ayon_core.pipeline.create import CreatedInstance


def _get_maketx_args():
    """Return `maketx` CLI args or raise `PublishError` if unavailable."""
    try:
        return get_oiio_tool_args("maketx")
    except ToolNotFoundError:
        raise PublishError("OpenImageIO is not available on the machine")


def convert_to_tx(
    source,
    ocio_config_path=None,
    colorspace=None,
    target_colorspace=None,
    staging_dir=None,
    log=None,
    maketx_args=None,
):
    """Process the texture.

    This function requires the `maketx` executable to be available in an
    OpenImageIO toolset detectable by AYON.

    Args:
        source (str): Path to source file.
        ocio_config_path (str): Path to the OCIO config file.
        colorspace (str): Colorspace of the source file.
        target_colorspace (str): Target colorspace
        staging_dir (str): Output directory to write to.
        log (logging.Logger): Python logger.
        maketx_args (list[str], optional): Pre-resolved `maketx` CLI args
            from `get_oiio_tool_args("maketx")`.

    Returns:
        str: The resulting texture path.

    """

    if maketx_args is None:
        maketx_args = _get_maketx_args()

    # Define .tx filepath in staging if source file is not .tx
    fname, ext = os.path.splitext(os.path.basename(source))
    if ext == ".tx":
        return source

    # Hardcoded default arguments for maketx conversion based on Arnold's
    # txManager in Maya
    args = [
        # unpremultiply before conversion (recommended when alpha present)
        "--unpremult",
        # use oiio-optimized settings for tile-size, planarconfig, metadata
        "--oiio",
        "--filter", "lanczos3",
    ]

    if ocio_config_path:
        args.extend(["--colorconvert", colorspace, target_colorspace])
        args.extend(["--colorconfig", ocio_config_path])

    subprocess_args = maketx_args + [
        "-v",  # verbose
        "-u",  # update mode
        # --checknan doesn't influence the output file but aborts the
        # conversion if it finds any. So we can avoid it for the file hash
        "--checknan",
        source
    ]

    subprocess_args.extend(args)
    # if self.extra_args:
    #     subprocess_args.extend(self.extra_args)

    destination = os.path.join(staging_dir, fname + ".tx")
    subprocess_args.extend(["-o", destination])

    # We want to make sure we are explicit about what OCIO config gets
    # used. So when we supply no --colorconfig flag that no fallback to
    # an OCIO env var occurs.
    env = os.environ.copy()
    env.pop("OCIO", None)

    if log is not None:
        log.info(" ".join(subprocess_args))
    try:
        run_subprocess(subprocess_args, env=env)
    except Exception:
        if log is not None:
            log.error("Texture maketx conversion failed", exc_info=True)
        raise

    return destination


class ExtractMakeTX(publish.Extractor,
                    publish.ColormanagedPyblishPluginMixin,
                    publish.OptionalPyblishPluginMixin):
    """Extract MakeTX

    This requires color management to be enabled so that the MakeTX file
    generation is converted to the correct render colorspace.

    Adds an extra `tx` representation to the instance.

    """

    label = "Extract TX"
    hosts = ["substancepainter"]
    families = ["image"]
    settings_category = "substancepainter"

    # Settings
    optional = True
    # Run directly after textures export
    order = publish.Extractor.order - 0.099

    @classmethod
    def instance_matches_plugin_families(cls, instance: "CreatedInstance"):
        """Show the optional `Extract TX` toggle on Texture Set instances.

        This override only influences which attributes are shown in the
        Publisher UI, through `get_attr_defs_for_instance`. It does not
        affect the `process()` method, which still only runs on the `image`
        family instances.

        It is needed because the creator instance the artist sees in the
        Publisher is the `textureSet` instance, while `CollectTextureSet`
        splits that instance into separate `image` family instances. Since
        the texture set instance's own families are not `image`, the
        default family check would hide the optional `active` toggle from
        the artist completely. The `active` value is set on the texture set
        instance and copied onto the split `image` instances, where
        `is_active()` reads it.
        """
        identifier = "io.openpype.creators.substancepainter.textureset"
        return instance.creator_identifier == identifier

    def process(self, instance):
        if not self.is_active(instance.data):
            return

        representations: "list[dict]" = instance.data["representations"]
        # If a tx representation is present we skip extraction
        if any(repre["name"] == "tx" for repre in representations):
            return

        for representation in list(representations):
            tx_representation = copy.deepcopy(representation)
            tx_representation["name"] = "tx"
            tx_representation["ext"] = "tx"

            colorspace_data: dict = tx_representation.get("colorspaceData", {})
            if not colorspace_data:
                self.log.debug(
                    "Skipping .tx conversion for representation "
                    f"{representation['name']} because it has no colorspace "
                    "data.")
                continue

            context_data = instance.context.data
            colorspace: str = colorspace_data["colorspace"]
            ocio_config_path: str = colorspace_data["config"]["path"]
            ocio_cache = context_data.setdefault(
                "_ocio_config_colorspaces", {}
            )
            if ocio_config_path not in ocio_cache:
                ocio_cache[ocio_config_path] = get_ocio_config_colorspaces(
                    ocio_config_path
                )
            roles = ocio_cache[ocio_config_path]["roles"]
            target_colorspace = roles["scene_linear"]["colorspace"]
            is_data = colorspace == roles.get("data", {}).get("colorspace")
            if not is_data:
                colorspace_data["colorspace"] = target_colorspace
            tx_ocio_config_path = None if is_data else ocio_config_path

            if "_oiio_maketx_args" not in context_data:
                context_data["_oiio_maketx_args"] = _get_maketx_args()
            maketx_args = context_data["_oiio_maketx_args"]

            source_files = representation["files"]
            is_sequence = isinstance(source_files, (list, tuple))
            if not is_sequence:
                source_files = [source_files]

            # Generate the TX files
            tx_files = []
            staging_dir = representation.get("stagingDir",
                                             instance.data["stagingDir"])
            for source_filename in source_files:
                source_filepath = os.path.join(staging_dir, source_filename)
                self.log.debug(f"Converting to .tx: {source_filepath}")
                tx_filepath = convert_to_tx(
                    source_filepath,
                    ocio_config_path=tx_ocio_config_path,
                    colorspace=colorspace,
                    target_colorspace=target_colorspace,
                    staging_dir=staging_dir,
                    log=self.log,
                    maketx_args=maketx_args,
                )
                tx_filename = os.path.basename(tx_filepath)
                tx_files.append(tx_filename)

            # Make sure to store again as single file it was also in the
            # original representation
            if not is_sequence:
                tx_files = tx_files[0]

            tx_representation["files"] = tx_files

            representations.append(tx_representation)

            # Only ever one `tx` representation is needed
            break

        else:
            self.log.warning(
                "No .tx file conversions occurred. This may happen because"
                " no representations were found with colorspace data."
            )
