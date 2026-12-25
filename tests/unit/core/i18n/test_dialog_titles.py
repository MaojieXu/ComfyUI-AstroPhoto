"""Check node source picker titles use the shared translations."""

import pytest

from astrophoto.api.routes import node_preview


@pytest.mark.parametrize(
    (
        "selected_source_kind",
        "requested_public_locale",
        "picked_source_kind",
        "expected_dialog_title",
    ),
    [
        ("program", "en", "file", "Select command-line program"),
        ("program", "zh", "file", "选择命令行程序"),
        ("file", "en", "file", "Select astrophotography source"),
        ("folder", "zh", "folder", "选择天文素材"),
    ],
)
def test_pick_uses_localized_source_dialog_title(
    monkeypatch,
    selected_source_kind,
    requested_public_locale,
    picked_source_kind,
    expected_dialog_title,
):
    picker_invocation_arguments = []
    cancelled_picker_result = {"status": "cancelled", "path": None}
    monkeypatch.setattr(
        node_preview,
        "select_host_source_path",
        lambda requested_source_kind, requested_source_title: (
            picker_invocation_arguments.append((requested_source_kind, requested_source_title)) or cancelled_picker_result
        ),
    )
    source_picker_request = node_preview.SourcePickerInput(
        kind=selected_source_kind,
        language=requested_public_locale,
    )
    assert node_preview._resolve_source_selection(source_picker_request) == cancelled_picker_result
    assert picker_invocation_arguments == [(picked_source_kind, expected_dialog_title)]
