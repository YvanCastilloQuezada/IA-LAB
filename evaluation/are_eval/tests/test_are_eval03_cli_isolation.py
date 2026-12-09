import ast
from pathlib import Path


def _source():
    return Path(__file__).parents[1].joinpath(
        "engine", "are_research_harness.py"
    ).read_text(encoding="utf-8")


def _function(tree, name):
    return next(
        node for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == name
    )


def test_eval03_cli_requires_campaign_modality_and_checkpoint_path():
    tree = ast.parse(_source())
    main = _function(tree, "main")
    calls = {
        node.args[0].value
        for node in ast.walk(main)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "add_argument"
        and node.args and isinstance(node.args[0], ast.Constant)
    }
    assert {"--campaign-id", "--modality", "--checkpoint-path"} <= calls


def test_eval03_configuration_precedes_session_lock():
    tree = ast.parse(_source())
    main = _function(tree, "main")
    calls = []
    for node in ast.walk(main):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            calls.append((node.func.id, node.lineno))
    configure = next(line for name, line in calls if name == "_configure_eval03_batch")
    lock = next(line for name, line in calls if name == "_acquire_session_lock")
    assert configure < lock


def test_eval03_batch_uses_isolated_campaign_model_checkpoint_modality_and_batch_path():
    tree = ast.parse(_source())
    fn = _function(tree, "_configure_eval03_batch")
    constants = {
        node.value for node in ast.walk(fn)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }
    assert {"ARE-EVAL-03", "checkpoint_sha256", "STANDARD", "THINKING"} <= constants
    assert "_secure_create_results_tree" in {
        node.func.id for node in ast.walk(fn)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }


def test_checkpoint_hash_is_computed_from_regular_file_without_symlink_following():
    tree = ast.parse(_source())
    fn = _function(tree, "_sha256_regular_file_no_symlink")
    attrs = {
        node.attr for node in ast.walk(fn)
        if isinstance(node, ast.Attribute)
    }
    assert "O_NOFOLLOW" in attrs
    assert "fstat" in attrs
    assert "sha256" in attrs


def test_batch_budget_is_created_inside_isolated_results_root():
    tree = ast.parse(_source())
    fn = _function(tree, "_configure_eval03_batch")
    calls = [
        node for node in ast.walk(fn)
        if isinstance(node, ast.Call)
    ]
    batch_budget_calls = [
        node for node in calls
        if isinstance(node.func, ast.Name) and node.func.id == "BatchBudget"
    ]
    assert len(batch_budget_calls) == 1
    call = batch_budget_calls[0]
    assert isinstance(call.args[0], ast.BinOp)
    assert isinstance(call.args[0].left, ast.Name)
    assert call.args[0].left.id == "RESULTS"


def test_eval03_runner_receives_full_budget_identity_and_controller():
    tree = ast.parse(_source())
    main = _function(tree, "main")
    source = _source()
    assert "budget_controller=budget_controller" in source
    assert "checkpoint_sha256=checkpoint_sha256" in source
    assert "campaign_id=args.campaign_id" in source
    assert "modality=args.modality" in source


def test_legacy_eval02_results_constant_remains_unchanged():
    source = _source()
    assert '_EXPECTED_RESULTS = (_HARNESS_ROOT / "results" / "ARE-EVAL-02-R2").resolve()' in source
    assert '_CONFIG_RESULTS != _EXPECTED_RESULTS' in source


def test_budget_manifest_uses_campaign_specific_filename():
    runner = Path(__file__).parents[1].joinpath(
        "engine", "are_eval02_runner.py"
    ).read_text(encoding="utf-8")
    assert 'f"ARE-EVAL-03-batch-{batch_id}.json" if budget_mode' in runner


def _load_path_helpers(tmp_path):
    import hashlib
    import os
    import re
    import stat
    tree = ast.parse(_source())
    selected = [
        _function(tree, "_open_directory_fd"),
        _function(tree, "_secure_create_results_tree"),
        _function(tree, "_sha256_regular_file_no_symlink"),
    ]
    module = ast.Module(body=selected, type_ignores=[])
    namespace = {
        "os": os, "Path": Path, "stat": stat, "re": re,
        "hashlib": hashlib, "_HARNESS_ROOT": tmp_path,
    }
    exec(compile(module, "<p24-path-helpers>", "exec"), namespace)
    return namespace


def test_secure_results_tree_creates_expected_independent_hierarchy(tmp_path):
    helpers = _load_path_helpers(tmp_path)
    path = helpers["_secure_create_results_tree"](
        ["ARE-EVAL-03", "mellum", "a" * 64, "STANDARD", "a1b2c3d4"]
    )
    assert path.is_dir()
    assert path.relative_to(tmp_path).parts == (
        "results", "ARE-EVAL-03", "mellum", "a" * 64, "STANDARD", "a1b2c3d4"
    )
    assert path.stat().st_mode & 0o777 == 0o700


def test_secure_results_tree_rejects_symlinked_results_root(tmp_path):
    import os
    outside = tmp_path / "outside"
    outside.mkdir()
    os.symlink(outside, tmp_path / "results")
    helpers = _load_path_helpers(tmp_path)
    try:
        helpers["_secure_create_results_tree"](["ARE-EVAL-03"])
    except OSError:
        pass
    else:
        raise AssertionError("SYMLINKED_RESULTS_ROOT_ACCEPTED")


def test_checkpoint_hash_helper_rejects_symlinked_checkpoint(tmp_path):
    import os
    real = tmp_path / "model.gguf"
    real.write_bytes(b"checkpoint-fixture")
    link = tmp_path / "model-link.gguf"
    os.symlink(real, link)
    helpers = _load_path_helpers(tmp_path)
    try:
        helpers["_sha256_regular_file_no_symlink"](link)
    except OSError:
        pass
    else:
        raise AssertionError("SYMLINKED_CHECKPOINT_ACCEPTED")


def test_checkpoint_hash_helper_hashes_exact_regular_file(tmp_path):
    import hashlib
    checkpoint = tmp_path / "model.gguf"
    payload = b"exact-checkpoint-fixture"
    checkpoint.write_bytes(payload)
    helpers = _load_path_helpers(tmp_path)
    assert helpers["_sha256_regular_file_no_symlink"](checkpoint) == hashlib.sha256(payload).hexdigest()
