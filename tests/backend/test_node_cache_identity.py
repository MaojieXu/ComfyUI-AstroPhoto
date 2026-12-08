"""Node cache identity: workflow and node execution ids map to separate safe directories."""

from pathlib import Path
from uuid import uuid4

import pytest

from astrophoto.core.errors import StorageError
from astrophoto.storage.node_results import NodeResultStore, node_scope
from astrophoto.workflow.execution.inputs import result_scope

UNSAFE = frozenset('<>:"/\\|?*')


def publish(scope, contents):
    with scope.prepare() as temporary:
        work = Path(temporary)
        image = scope.output(work, "image", "result.fit")
        image.parent.mkdir(parents=True)
        image.write_bytes(contents)
        scope.publish(work, files=(image,))


def directory_names(scope, root):
    return scope.root.relative_to(root).parts


def test_two_workflows_sharing_one_node_id_keep_separate_results(tmp_path):
    store = NodeResultStore(tmp_path)
    first = store.for_scope(node_scope("workflow-a", "9"))
    second = store.for_scope(node_scope("workflow-b", "9"))

    assert first.root == tmp_path / "runtime/cache/wf-workflow-a/node-9"
    assert second.root == tmp_path / "runtime/cache/wf-workflow-b/node-9"
    publish(first, b"first")
    publish(second, b"second")

    assert first.output(first.root, "image", "result.fit").read_bytes() == b"first"
    assert second.output(second.root, "image", "result.fit").read_bytes() == b"second"


def test_subgraph_execution_id_becomes_one_safe_directory_name(tmp_path):
    store = NodeResultStore(tmp_path)
    copied_subgraph = store.for_scope(node_scope("workflow-a", "72:67"))
    source_subgraph = store.for_scope(node_scope("workflow-a", "74:67"))

    assert directory_names(copied_subgraph, tmp_path) == ("runtime", "cache", "wf-workflow-a", "node-72%3a67")
    assert directory_names(source_subgraph, tmp_path) == ("runtime", "cache", "wf-workflow-a", "node-74%3a67")
    publish(copied_subgraph, b"copied")
    publish(source_subgraph, b"source")
    assert copied_subgraph.root.is_dir() and source_subgraph.root.is_dir()


@pytest.mark.parametrize("node_id", [
    "72:67", "9", "node 9", "9/../8", "a\\b", 'sta*r?"<>|', "trail.", "trail ", ".leading",
    "CON", "nul", "lpt1", "图像-1", "İstanbul", "summary", "WORKING-1", "retired-2", "versions",
])
def test_hostile_node_ids_map_to_creatable_directories(tmp_path, node_id):
    name = node_scope("workflow-a", node_id).split("/")[1]

    assert not set(name) & UNSAFE
    assert name.isascii() and not any(ord(char) < 32 for char in name)
    assert name == name.casefold() and not name.endswith((".", " "))
    (tmp_path / name).mkdir()
    assert (tmp_path / name).is_dir()


@pytest.mark.parametrize(("left", "right"), [
    ("AbC", "abc"), ("9", "9 "), ("trail", "trail."), ("a.b", "a..b"), ("%41", "A"),
    ("72:67", "72%3a67"), ("İ", "i̇"), ("x" * 300 + "left", "x" * 300 + "right"),
])
def test_distinct_identities_never_share_a_directory_on_a_case_insensitive_volume(tmp_path, left, right):
    store = NodeResultStore(tmp_path)
    first = store.for_scope(node_scope("workflow-a", left))
    second = store.for_scope(node_scope("workflow-a", right))

    assert first.root != second.root
    assert str(first.root).casefold() != str(second.root).casefold()


def test_long_identities_are_named_by_digest(tmp_path):
    name = node_scope("w" * 300, "n" * 300)
    workflow, node = name.split("/")

    assert workflow.startswith("wf-%h") and len(workflow) <= 69
    assert node.startswith("node-%h") and len(node) <= 71
    assert node_scope(workflow.removeprefix("wf-"), node.removeprefix("node-")) != name
    (tmp_path / "runtime/cache").joinpath(workflow, node).mkdir(parents=True)
    assert (tmp_path / "runtime/cache").joinpath(workflow, node).is_dir()


@pytest.mark.parametrize("metadata", [
    None, {}, {"workflow": None}, {"workflow": {}}, {"workflow": {"id": None}}, {"workflow": {"id": ""}},
    {"workflow": "workflow-a"},
])
def test_missing_workflow_metadata_is_reported_instead_of_sharing_a_scope(metadata):
    with pytest.raises(StorageError) as failure:
        result_scope("", metadata, "9")
    assert failure.value.code == "INVALID_REQUEST"


@pytest.mark.parametrize("node_id", ["", None, 0.5, b"9"])
def test_missing_node_execution_id_is_reported(node_id):
    with pytest.raises(StorageError) as failure:
        result_scope("", {"workflow": {"id": "workflow-a"}}, node_id)
    assert failure.value.code == "INVALID_REQUEST"


def test_caller_token_cannot_address_a_derived_workflow_scope():
    metadata = {"workflow": {"id": "workflow-a"}}
    for token in ("wf-workflow-a/node-9", "wf-workflow-a", "explicit/" + str(uuid4())):
        with pytest.raises(StorageError) as failure:
            result_scope(token, metadata, "9")
        assert failure.value.code == "INVALID_REQUEST"


def test_host_workflow_and_execution_identity_build_the_scope(tmp_path):
    metadata = {"workflow": {"id": "workflow-a"}}

    assert result_scope("", metadata, "72:67") == node_scope("workflow-a", "72:67")
    assert result_scope("", metadata, 9) == node_scope("workflow-a", "9")
    assert result_scope(str(uuid4()), metadata, "9") not in ("", result_scope("", metadata, "9"))


@pytest.mark.parametrize("scope", [
    "", "..", "../escape", "workflow-a", "wf-workflow-a", "wf-workflow-a/node-9/../..",
    "wf-workflow-a/../../escape", "wf-workflow-a/node-9/extra", "WF-workflow-a/node-9",
    "wf-workflow-a/NODE-9", "wf-workflow-a/node-9 ", "wf-workflow-a/node-9\x00", "explicit/not-a-token",
    "explicit/../node-9", "/wf-workflow-a/node-9", "wf-workflow-a\\node-9", None, 9,
])
def test_scopes_outside_the_cache_grammar_are_rejected(tmp_path, scope):
    store = NodeResultStore(tmp_path)

    with pytest.raises(StorageError) as failure:
        store.for_scope(scope)
    assert failure.value.code == "INVALID_REQUEST"
    assert not store.root.exists()


def test_caller_token_owns_one_explicit_scope(tmp_path):
    store = NodeResultStore(tmp_path)
    token = str(uuid4())
    scope = store.for_scope(token)
    other = str(uuid4())

    assert scope.root == tmp_path / "runtime/cache/explicit" / token
    assert store.for_scope(f"explicit/{token}").root == scope.root
    assert store.for_scope(other).root != scope.root
    publish(scope, b"result")
    assert store.for_scope(f"explicit/{token}").output(scope.root, "image", "result.fit").read_bytes() == b"result"


def test_recovery_clears_two_level_scopes_and_leaves_cache_buckets_alone(tmp_path):
    store = NodeResultStore(tmp_path)
    derived = store.for_scope(node_scope("workflow-a", "9"))
    explicit = store.for_scope(str(uuid4()))
    for scope in (derived, explicit):
        (scope.root / "retired-leftover").mkdir(parents=True)
        (scope.root / "working-leftover" / "outputs").mkdir(parents=True)
    bucket = tmp_path / "runtime/cache/previews"
    bucket.mkdir(parents=True)
    (bucket / "entry.cache").write_bytes(b"cached")

    store.recover()

    assert not derived.root.exists() and not explicit.root.exists()
    assert not (tmp_path / "runtime/cache/wf-workflow-a").exists()
    assert not (tmp_path / "runtime/cache/explicit").exists()
    assert (bucket / "entry.cache").read_bytes() == b"cached"
