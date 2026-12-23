import ast
from pathlib import Path


def test_main_window_style_preserves_unrelated_flags_and_appears_on_taskbar():
    path = Path(__file__).resolve().parents[1] / "droidops/app.py"
    source = ast.parse(path.read_text(encoding="utf-8"))
    node = next(
        n
        for n in source.body
        if isinstance(n, ast.FunctionDef) and n.name == "taskbar_window_style"
    )
    module = {}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), module)
    style = module["taskbar_window_style"]
    assert style(0) == 0x40000
    assert style(0x80) == 0x40000
    assert style(0x80020) == 0xC0020
    assert style(style(0x80)) == style(0x80)
