import logging
import shutil
import time
from enum import Enum
from pathlib import Path
from typing import List
from uuid import UUID, uuid4

from docker.models.containers import Container
from result import Err, Ok, Result, is_err, is_ok
from tqdm import tqdm
from tqdm.contrib.logging import logging_redirect_tqdm

from config.docker import DockerConfig
from config.test import TestConfig
from logger import setup_logging
from utils import discover_versions
from utils.args import Args, ArgsArguments, Argument, get_args
from utils.docker import DockerHelper
from utils.minecraft import MinecraftHelper


class TestCleanup(Enum):
    CLEAN_BEFORE = "before"
    CLEAN_AFTER = "after"
    CLEAN_ON_SUCCESS = "success"
    CLEAN_ONLY = "only"


class TestArgs(Args):
    versions: list[str] | None = None
    clean: TestCleanup | None = None


def main():
    args: TestArgs = get_args(
        ArgsArguments(
            args_model=TestArgs,
            description="Test a version(s) of PaperMC Docker image.",
            arguments={
                "versions": Argument(
                    help="The version(s) to test. If omitted, all versions will be tested.",
                    kwargs={"nargs": "*"},
                ),
                "clean": Argument(
                    name_or_flags=["--clean"],
                    help="Specify when to clean the test environment or perform cleanup only.",
                ),
            },
        )
    )

    setup_logging(args.verbosity)

    if args.clean is TestCleanup.CLEAN_ONLY:
        _clean_test_environment()
        logging.info("Cleanup completed. Exiting.")
        exit(0)

    if args.clean is TestCleanup.CLEAN_BEFORE:
        _clean_test_environment()

    try:
        if args.versions:
            result = test_all(versions=args.versions, progress=args.progress)
        else:
            result = test_all(progress=args.progress)
    except KeyboardInterrupt:
        result = Err("Test process interrupted by user.")

    if args.clean is TestCleanup.CLEAN_AFTER:
        _clean_test_environment()

    if is_ok(result):
        if args.clean is TestCleanup.CLEAN_ON_SUCCESS:
            _clean_test_environment()

        logging.info(f"Test process succeeded: {result.unwrap()}")
    else:
        logging.error(f"Test process failed: {result.unwrap_err()}")
        exit(1)


def _clean_test_environment():
    logging.info("Cleaning test environment...")
    shutil.rmtree(TestConfig.TEST_PATH, ignore_errors=True)
    logging.info("Test environment cleaned.")

    if TestConfig.TEST_PATH.exists():
        logging.warning(f"Test path '{TestConfig.TEST_PATH}' still exists after cleanup.")


def _setup_test_environment(path: Path = TestConfig.TEST_PATH) -> None:
    DockerHelper.remove(TestConfig.CONTAINER_NAME, force=True)

    if path.exists():
        shutil.rmtree(path, ignore_errors=True)

    path.mkdir(parents=True, exist_ok=True)
    path.chmod(0o777)
    eula_file = path / "eula.txt"
    eula_file.write_text("eula=true", encoding="utf-8")
    eula_file.chmod(0o666)


def _cleanup_test_environment(container: Container, path: Path = TestConfig.TEST_PATH) -> None:
    DockerHelper.remove(container, force=True)

    shutil.rmtree(path, ignore_errors=True)


def test(tag: str, *, progress: bool = False) -> Result[str, str]:
    uuid: UUID = uuid4()
    path = TestConfig.TEST_PATH / str(uuid)
    while path.exists():
        uuid = uuid4()
        path = TestConfig.TEST_PATH / str(uuid)

    _setup_test_environment(path)
    image_name = f"endkind/{DockerConfig.IMAGE_NAME}:{tag}"

    container = DockerHelper.create(
        image_name,
        container_name=TestConfig.CONTAINER_NAME,
        ports=[(25565, 25565)],
        volumes=[(path, "/data")],
        auto_remove=True,
    )

    if is_ok(container):
        container = container.unwrap()
    else:
        return Err(container.unwrap_err())

    try:
        container.start()
    except Exception as exc:
        _cleanup_test_environment(container, path)
        return Err(f"Container failed to start for image '{image_name}': {exc}")

    time.sleep(5)

    if not DockerHelper.is_running(
        container,
        attempts=TestConfig.ATTEMPTS,
        attempt_delay=TestConfig.ATTEMPT_RETRY_DELAY,
        progress=progress,
    ).unwrap_or(False):
        _cleanup_test_environment(container, path)
        return Err(f"Container failed to start for image '{image_name}'")

    if not DockerHelper.is_healthy(
        container,
        attempts=TestConfig.ATTEMPTS,
        attempt_delay=TestConfig.ATTEMPT_RETRY_DELAY,
        progress=progress,
    ).unwrap_or(False):
        _cleanup_test_environment(container, path)
        return Err(f"Container is not healthy for image '{image_name}'")

    result = MinecraftHelper.is_minecraft_server_reachable(
        "127.0.0.1",
        25565,
        TestConfig.ATTEMPTS,
        TestConfig.ATTEMPT_RETRY_DELAY,
        progress,
    )

    _cleanup_test_environment(container, path)

    if is_err(result):
        return Err(f"Minecraft Server is not reachable: {result.unwrap_err()}")

    return Ok(f"Docker image '{image_name}' tested successfully")


def test_all(versions: List[str] | None = None, *, progress: bool = False) -> Result[str, str]:
    """
    Test all available Docker images by auto-discovering available configurations.
    """

    if versions is None:
        versions = discover_versions()

    if not versions:
        return Err("No versions found")

    logging.debug(f"Found {len(versions)} versions:")
    for version in versions:
        logging.debug(f" - {DockerConfig.IMAGE_NAME}:{version}")
    logging.debug("")

    logging.info("Starting tests ...")
    logging.info("")

    success_count = 0

    with logging_redirect_tqdm():
        with tqdm(
            total=len(versions),
            desc="Testing Docker images",
            unit="test",
            position=0,
            leave=False,
            disable=not progress,
        ) as progress_bar:
            for version in versions:
                logging.info(f"--- Testing {DockerConfig.IMAGE_NAME}:{version} ---")
                result = test(version, progress=progress)

                if is_ok(result):
                    logging.info(f"✅ {result.unwrap()}")
                    logging.info("")
                    success_count += 1
                else:
                    logging.error(f"❌ {result.unwrap_err()}")
                    logging.error("")
                progress_bar.update(1)

    if success_count < len(versions):
        return Err(f"Test incomplete: only {success_count}/{len(versions)} succeeded")
    return Ok(f"Test complete: {success_count}/{len(versions)} succeeded")


if __name__ == "__main__":
    main()
