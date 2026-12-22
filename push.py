import logging
import subprocess
from typing import List

from result import Err, Ok, Result, is_err, is_ok
from tqdm import tqdm
from tqdm.contrib.logging import logging_redirect_tqdm

from config.docker import DockerConfig
from logger import setup_logging
from utils import discover_versions
from utils.args import Args, ArgsArguments, Argument, get_args


class PushArgs(Args):
    versions: list[str] | None = None


def main():
    args: PushArgs = get_args(
        ArgsArguments(
            args_model=PushArgs,
            description="Push a version(s) of PaperMC Docker image to Docker Hub.",
            arguments={
                "versions": Argument(
                    help="The version(s) to push. If omitted, all versions will be pushed.",
                    kwargs={"nargs": "*"},
                ),
            },
        )
    )

    setup_logging(args.verbosity)

    if args.versions:
        result = push_all(versions=args.versions, progress=args.progress)
    else:
        result = push_all(progress=args.progress)

    if is_ok(result):
        logging.info(f"Push process succeeded: {result.unwrap()}")
    elif is_err(result):
        logging.error(f"Push process failed: {result.unwrap_err()}")
        exit(1)


def push(tag: str) -> Result[str, str]:
    """
    Push a Docker image with the specified tag to Docker Hub.

    Args:
        tag: The tag of the image

    Returns:
        Result[str, str]: Ok with success message or Err with error message
    """
    try:
        image_name = f"endkind/{DockerConfig.IMAGE_NAME}:{tag}"

        cmd = ["docker", "push", image_name]

        logging.debug(f"Pushing Docker image: {image_name}")
        logging.debug(f"Command: {' '.join(cmd)}")

        subprocess.run(cmd, capture_output=True, text=True, check=True)

        if len(DockerConfig.ALT_IMAGE_NAME) > 0:
            for alt_name in DockerConfig.ALT_IMAGE_NAME:
                alt_image_name = f"endkind/{alt_name}:{tag}"
                push_cmd = ["docker", "push", alt_image_name]
                logging.debug(f"Pushing Docker image: {alt_image_name}")
                logging.debug(f"Command: {' '.join(push_cmd)}")
                subprocess.run(push_cmd, capture_output=True, text=True, check=True)

        return Ok(f"Docker image '{image_name}' pushed successfully")

    except subprocess.CalledProcessError as e:
        error_msg = f"Docker push failed: {e.stderr if e.stderr else e.stdout}"
        return Err(error_msg)
    except Exception as e:
        return Err(f"Unexpected error: {str(e)}")


def push_all(versions: List[str] | None = None, *, progress: bool = False) -> Result[str, str]:
    """
    Push Docker images based on successful builds from manifest.
    """

    if versions is None:
        versions = discover_versions()

    if not versions:
        return Err("No build configurations found!")

    logging.debug(f"Found {len(versions)} build configurations:")
    for version in versions:
        logging.debug(f"- {DockerConfig.IMAGE_NAME}:{version}")
    logging.debug("")

    logging.info("Starting pushes ...")
    logging.info("")

    success_count = 0

    with logging_redirect_tqdm():
        with tqdm(
            total=len(versions),
            desc="Pushing Docker images",
            unit="push",
            position=0,
            leave=False,
            disable=not progress,
        ) as progress_bar:
            for version in versions:
                logging.info(f"--- Pushing {DockerConfig.IMAGE_NAME}:{version} ---")
                result = push(version)

                if is_ok(result):
                    logging.info(f"✅ {result.unwrap()}")
                    logging.info("")
                    success_count += 1
                else:
                    logging.error(f"❌ {result.unwrap_err()}")
                    logging.error("")
                progress_bar.update(1)

    if success_count < len(versions):
        return Err(f"Push incomplete: only {success_count}/{len(versions)} succeeded")
    return Ok(f"Push complete: {success_count}/{len(versions)} succeeded")


if __name__ == "__main__":
    main()
