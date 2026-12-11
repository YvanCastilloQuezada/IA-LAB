import ast
from pathlib import Path


def _source():
    return Path(__file__).parents[1].joinpath(
        "engine", "are_research_harness.py"
    ).read_text(encoding="utf-8")


def test_agent_run_exposes_fail_closed_budget_contract():
    tree = ast.parse(_source())
    function = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "agent_run"
    )
    names = {arg.arg for arg in function.args.args + function.args.kwonlyargs}
    assert {"budget_controller", "budget_session_key", "budget_limits"} <= names


def test_budget_settlement_follows_sqlite_jsonl_and_audit_closure():
    tree = ast.parse(_source())
    function = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "agent_run"
    )
    calls = []
    for node in ast.walk(function):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute):
                calls.append((node.func.attr, node.lineno))
    lines = _source().splitlines()
    finish = next(i for i, line in enumerate(lines) if "store.finish_session(" in line)
    append = next(i for i, line in enumerate(lines[finish:], finish) if "_append_jsonl(log, final_record)" in line)
    audit = next(i for i, line in enumerate(lines[append:], append) if 'audit(model, "session_finished", final_record)' in line)
    settle = next(i for i, line in enumerate(lines[audit:], audit) if "budget_controller.settle(" in line)
    assert finish < append < audit < settle


def test_budget_mode_uses_generation_cap_and_does_not_apply_legacy_clamps():
    source = _source()
    assert "max_generation_tokens = budget_limits[\"max_generation_tokens\"]" in source
    assert "output_reserve=max_generation_tokens" in source
    assert "max_generation_tokens, remaining_tokens - estimated_prompt" in source
    assert "max_steps = max(1, min(int(max_steps), 100))" in source

def test_eval03_modality_maps_to_explicit_template_boolean():
    tree = ast.parse(_source())
    helper = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "_eval03_chat_template_kwargs"
    )
    namespace = {}
    isolated = ast.Module(body=[helper], type_ignores=[])
    exec(compile(isolated, "are_research_harness.py", "exec"), namespace)
    assert namespace["_eval03_chat_template_kwargs"]("STANDARD") == {"enable_thinking": False}
    assert namespace["_eval03_chat_template_kwargs"]("THINKING") == {"enable_thinking": True}
    try:
        namespace["_eval03_chat_template_kwargs"]("UNSUPPORTED")
    except ValueError as exc:
        assert str(exc) == "MODALITY_INVALID"
    else:
        raise AssertionError("UNSUPPORTED modality was accepted")

def test_agent_run_transmits_template_kwargs_only_in_budget_mode():
    tree = ast.parse(_source())
    function = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "agent_run"
    )
    source = ast.get_source_segment(_source(), function)
    assert 'body["chat_template_kwargs"]' in source
    assert '_eval03_chat_template_kwargs(modality)' in source
    assert "if budget_mode:" in source
