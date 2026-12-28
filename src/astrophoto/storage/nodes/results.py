"""Disposable working files and staged node results within one node cache directory."""

import os
import stat
from pathlib import Path

from ...core.filesystem.operations import rename_without_replacement
from ...core.filesystem.paths import inspect_storage_key, join_storage_key, resolve_checked_path
from ..matrices import ZARR_IMAGE_SUFFIX
from ..media.identity import read_media_file_identity
from .cache import encode_cache_label, remove_cache_tree, resolve_owned_cache_paths, validate_cache_membership


def _remove_empty_cache_directories(
    starting_cache_directory: Path,
    owning_cache_directory: Path,
) -> None:
    """Remove empty cache ancestors up to the owning cache directory.

    Args:
        starting_cache_directory: Lowest cache directory to remove when empty.
        owning_cache_directory: Node cache root retained even when it becomes empty.
    """
    resolved_owner_directory, current_cache_directory = resolve_owned_cache_paths(owning_cache_directory, starting_cache_directory)
    while current_cache_directory != resolved_owner_directory:
        resolved_empty_directory = resolve_checked_path(current_cache_directory)
        try:
            resolved_empty_directory.rmdir()
        except OSError:
            return
        current_cache_directory = current_cache_directory.parent


class NodeWorkingFileStore:
    """Own working files and conversion stages below one node cache directory."""

    def __init__(self, node_cache_directory: Path) -> None:
        """Bind working-file storage to one verified node cache directory.

        Args:
            node_cache_directory: Node cache directory that owns every working path.
        """
        self.node_cache_directory = resolve_checked_path(node_cache_directory)

    def resolve_working_file_path(self, node_result_generation: int, result_port_name: str) -> Path:
        """Resolve the reusable working-file location for one node result port.

        Args:
            node_result_generation: Node result generation that owns the working file.
            result_port_name: Output port whose converted working file is addressed.

        Returns:
            Working-file path nested below this store's node cache directory.
        """
        encoded_port_label = encode_cache_label(result_port_name)
        return join_storage_key(
            self.node_cache_directory,
            f"working/{node_result_generation}/{encoded_port_label}.fits",
        )

    def allocate_working_stage_path(self, working_stage_token: int) -> Path:
        """Allocate one exclusive temporary location for a working-file conversion.

        Args:
            working_stage_token: Unique numeric token identifying this temporary stage.

        Returns:
            Not-yet-created stage file path whose parent directory now exists.
        """
        working_stage_file_path = join_storage_key(
            self.node_cache_directory,
            f"temp/working-{working_stage_token}/image.fits",
        )
        working_stage_file_path.parent.mkdir(parents=True)
        return working_stage_file_path

    def publish_working_file(
        self,
        source_file_path: Path,
        node_result_generation: int,
        result_port_name: str,
    ) -> Path:
        """Publish one owned stage file as a reusable working file without replacement.

        Args:
            source_file_path: Completed temporary working file nested below this node cache directory.
            node_result_generation: Node result generation that owns the published working file.
            result_port_name: Output port whose converted working file is published.

        Returns:
            Published reusable working-file path.
        """
        _, resolved_source_file_path = resolve_owned_cache_paths(self.node_cache_directory, source_file_path)
        target_working_file_path = self.resolve_working_file_path(node_result_generation, result_port_name)
        target_working_file_path.parent.mkdir(parents=True, exist_ok=True)
        rename_without_replacement(resolved_source_file_path, target_working_file_path)
        return target_working_file_path

    def _remove_working_entry(self, cache_entry_path: Path) -> None:
        """Remove an owned cache entry and prune its empty ancestors below the node.

        Args:
            cache_entry_path: File or directory nested below this node cache directory.
        """
        _, resolved_cache_entry = resolve_owned_cache_paths(self.node_cache_directory, cache_entry_path)
        if resolved_cache_entry.is_file():
            resolved_cache_entry.unlink()
        elif resolved_cache_entry.exists():
            remove_cache_tree(self.node_cache_directory, resolved_cache_entry)
        _remove_empty_cache_directories(resolved_cache_entry.parent, self.node_cache_directory)

    def remove_working_file(self, node_result_generation: int, result_port_name: str) -> None:
        """Remove one reusable working file and its empty cache ancestors.

        Args:
            node_result_generation: Node result generation that owns the working file.
            result_port_name: Output port whose working file is removed.
        """
        target_working_file_path = self.resolve_working_file_path(node_result_generation, result_port_name)
        self._remove_working_entry(target_working_file_path)

    def remove_working_stage(self, stage_file_path: Path) -> None:
        """Remove one owned conversion stage and its empty cache ancestors.

        Args:
            stage_file_path: Stage file nested below this store's node cache directory.
        """
        self._remove_working_entry(stage_file_path)


class NodeResultStageStore:
    """Collect staged node outputs until whole-directory publication or cleanup."""

    def __init__(self, node_cache_directory: Path, stage_directory_path: Path) -> None:
        """Bind one result stage below its verified owning node directory.

        Args:
            node_cache_directory: Node cache directory that owns staged and published results.
            stage_directory_path: Generation-specific staging directory nested below the node cache.
        """
        self.node_cache_directory, self.stage_directory_path = resolve_owned_cache_paths(node_cache_directory, stage_directory_path)
        self.relative_file_keys_by_port: dict[str, str] = {}
        self.output_bytes_by_port: dict[str,int] = {}

    def _inspect_staged_output(self, relative_file_key: str) -> tuple[Path, os.stat_result | None]:
        """Check the output and every ancestor on each allocation or measurement.

        Args:
            relative_file_key: Output location relative to this stage's files directory.
        """
        output_file_path, output_file_stat = inspect_storage_key(self.stage_directory_path / "files", relative_file_key)
        validate_cache_membership(self.node_cache_directory, output_file_path)
        return output_file_path, output_file_stat

    def allocate_output_file_path(self, result_port_name: str, relative_file_key: str) -> Path:
        """Resolve one staged output path for a unique result port.

        Args:
            result_port_name: Unique output port identifier within this result stage.
            relative_file_key: Slash-separated file key below the stage's files directory.

        Returns:
            Staged output path whose parent directory has been created.

        Raises:
            ValueError: If the result port was already allocated for this stage.
        """
        if result_port_name in self.relative_file_keys_by_port:
            raise ValueError("Duplicate result port")
        output_file_path, _ = self._inspect_staged_output(relative_file_key)
        output_file_path.parent.mkdir(parents=True, exist_ok=True)
        self.relative_file_keys_by_port[result_port_name] = relative_file_key
        return output_file_path

    def measure_staged_output_bytes(self) -> int:
        """Measure all staged output files for cache accounting.

        Returns:
            Total staged output size in bytes.
        """
        if not self.relative_file_keys_by_port:
            raise ValueError("No result ports")
        measured_output_bytes = 0
        for output_port_name,relative_file_key in self.relative_file_keys_by_port.items():
            output_file_path, output_file_stat = self._inspect_staged_output(relative_file_key)
            if output_file_path.suffix == ZARR_IMAGE_SUFFIX:
                self.output_bytes_by_port[output_port_name] = read_media_file_identity(output_file_path, is_single_link_required=True).media_size_bytes
                measured_output_bytes += self.output_bytes_by_port[output_port_name]
                continue
            if output_file_stat is None or not stat.S_ISREG(output_file_stat.st_mode):
                raise ValueError("Missing result file")
            self.output_bytes_by_port[output_port_name] = output_file_stat.st_size
            measured_output_bytes += output_file_stat.st_size
        return measured_output_bytes

    def publish_staged_outputs(self, destination_directory_path: Path) -> None:
        """Move the complete staged output directory into place without replacement.

        Args:
            destination_directory_path: Node cache destination directory owned by the same node.
        """
        _, resolved_destination_directory = resolve_owned_cache_paths(self.node_cache_directory, destination_directory_path)
        staged_files_directory = resolve_checked_path(self.stage_directory_path / "files")
        resolved_destination_directory.parent.mkdir(exist_ok=True)
        rename_without_replacement(staged_files_directory, resolved_destination_directory)

    def remove_staged_outputs(self) -> None:
        """Remove the stage after publication or failure, including its empty ancestors."""
        remove_cache_tree(self.node_cache_directory, self.stage_directory_path)
        _remove_empty_cache_directories(self.stage_directory_path.parent, self.node_cache_directory)
