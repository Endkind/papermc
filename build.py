import logging
import os
import subprocess
from typing import List

from result import Err, Ok, Result, is_err, is_ok
from tqdm import tqdm
from tqdm.contrib.logging import logging_redirect_tqdm

from config.docker import DockerConfig
from logger import setup_logging
from utils import discover_versions
from utils.args import Args, ArgsArguments, Argument, get_args


class BuildArgs(Args):
    versions: list[str] | None = None


def main():
    args: BuildArgs = get_args(
        ArgsArguments(
            args_model=BuildArgs,
            description="Build a version(s) of PaperMC Docker image.",
            arguments={
                "versions": Argument(
                    help="The version(s) to build. If omitted, all versions will be built.",
                    kwargs={"nargs": "*"},
                )
            },
        )
    )

    setup_logging(args.verbosity)

    if args.versions:
        result = build_all(versions=args.versions, progress=args.progress)
    else:
        result = build_all(progress=args.progress)

    if is_ok(result):
        logging.info(f"Build process succeeded: {result.unwrap()}")
    elif is_err(result):
        logging.error(f"Build process failed: {result.unwrap_err()}")
        exit(1)


# region build
def build(tag: str) -> Result[str, str]:
    """
    Build a Docker image with the specified tag.

    Args:
        tag: The tag of the image

    Returns:
        Result[str, str]: Ok with success message or Err with error message
    """
    try:
        image_name = f"endkind/{DockerConfig.IMAGE_NAME}:{tag}"

        context_path = f"./versions/{tag}"

        if not os.path.exists(context_path):
            return Err(f"Build context path '{context_path}' does not exist")

        cmd = ["docker", "build", "-t", image_name, context_path]

        logging.debug(f"Building Docker image: {image_name}")
        logging.debug(f"Build context: {context_path}")
        logging.debug(f"Command: {' '.join(cmd)}")

        subprocess.run(cmd, capture_output=True, text=True, check=True)

        if len(DockerConfig.ALT_IMAGE_NAME) > 0:
            for alt_name in DockerConfig.ALT_IMAGE_NAME:
                alt_image_name = f"endkind/{alt_name}:{tag}"
                tag_cmd = ["docker", "tag", image_name, alt_image_name]
                logging.debug(f"Tagging Docker image: {alt_image_name}")
                logging.debug(f"Command: {' '.join(tag_cmd)}")
                subprocess.run(tag_cmd, capture_output=True, text=True, check=True)

        return Ok(f"Docker image '{image_name}' built successfully")

    except subprocess.CalledProcessError as e:
        error_msg = f"Docker build failed: {e.stderr if e.stderr else e.stdout}"
        return Err(error_msg)
    except Exception as e:
        return Err(f"Unexpected error: {str(e)}")


def build_all(versions: List[str] | None = None, *, progress: bool = False) -> Result[str, str]:
    """
    Build all available Docker images by auto-discovering available configurations.
    """

    if versions is None:
        versions = discover_versions()

    if not versions:
        return Err("No build configurations found!")

    logging.debug(f"Found {len(versions)} build configurations:")
    for version in versions:
        logging.debug(f" - {DockerConfig.IMAGE_NAME}:{version}")
    logging.debug("")

    logging.info("Starting builds ...")
    logging.info("")

    success_count = 0

    with logging_redirect_tqdm():
        with tqdm(
            total=len(versions),
            desc="Building Docker images",
            unit="image",
            position=0,
            leave=False,
            disable=not progress,
        ) as progress_bar:
            for version in versions:
                logging.info(f"--- Building {DockerConfig.IMAGE_NAME}:{version} ---")
                result = build(version)

                if is_ok(result):
                    logging.info(f"✅ {result.unwrap()}")
                    logging.info("")
                    success_count += 1
                else:
                    logging.error(f"❌ {result.unwrap_err()}")
                    logging.error("")
                progress_bar.update(1)

    if success_count < len(versions):
        return Err(f"Build incomplete: only {success_count}/{len(versions)} succeeded")
    return Ok(f"Build complete: {success_count}/{len(versions)} succeeded")


# endregion build

if __name__ == "__main__":
    main()
