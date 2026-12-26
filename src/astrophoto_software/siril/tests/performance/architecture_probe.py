"""Instrument the isolated copy only. Never patch the installed software."""

from tune_probes import replace_source_text


def configure_architecture_probe(bridge_module_path, workspace_directory_path, selected_architecture_variant):
    """Inject peer process identifiers into the isolated bridge copy for EX-ref.

    Args:
        bridge_module_path: Isolated image bridge module copied for instrumentation.
        workspace_directory_path: Benchmark workspace directory receiving peers.json.
        selected_architecture_variant: Architecture variant name being measured.
    """
    if selected_architecture_variant != "EX-ref":
        raise ValueError("Historical architectures support offline analysis only")
    injection_anchor_line = "        self.siril_pipe_session._is_worker_channel_active = True"
    replace_source_text(
        bridge_module_path,
        injection_anchor_line,
        injection_anchor_line + f"\n        Path({str(workspace_directory_path / 'peers.json')!r}).write_text("
        "json.dumps([self.siril_pipe_session._child_siril_process.pid, self.worker_process_identity[0]]))",
    )
