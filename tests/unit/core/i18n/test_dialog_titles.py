"""Check node source picker titles use the shared translations."""

import pytest

from astrophoto.api.routes import node_preview


@pytest.mark.parametrize(
    (
        "requested_source_kind",
        "dialog_language_code",
        "expected_picker_kind",
        "expected_dialog_title",
    ),
    [
        ("program", "en", "file", "Select command-line program"),
        ("program", "zh", "file", "选择命令行程序"),
        ("file", "en", "file", "Select astrophotography source"),
        ("folder", "zh", "folder", "选择天文素材"),
    ],
)
def test_source_picker_uses_expected_kind_and_localized_title(
    monkeypatch,
    requested_source_kind,
    dialog_language_code,
    expected_picker_kind,
    expected_dialog_title,
):
    picker_invocation_arguments = []
    cancelled_picker_result = {"status": "cancelled", "path": None}
    monkeypatch.setattr(
        node_preview,
        "select_host_source_path",
        lambda dialog_source_kind, dialog_window_title: (
            picker_invocation_arguments.append((dialog_source_kind, dialog_window_title)) or cancelled_picker_result
        ),
    )
    source_picker_request = node_preview.SourcePickerInput(
        kind=requested_source_kind,
        language=dialog_language_code,
    )
    assert node_preview._resolve_source_selection(source_picker_request) == cancelled_picker_result
    assert picker_invocation_arguments == [(expected_picker_kind, expected_dialog_title)]
