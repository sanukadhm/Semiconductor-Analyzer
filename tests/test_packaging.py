from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_windows_packaging_configuration_exists() -> None:
    spec = PROJECT_ROOT / "semiconductor-analyzer.spec"
    script = PROJECT_ROOT / "build_windows.ps1"
    pyproject = PROJECT_ROOT / "pyproject.toml"

    assert spec.is_file()
    assert script.is_file()
    assert pyproject.is_file()
    assert 'pyinstaller' in pyproject.read_text(encoding="utf-8").lower()
    assert "SemiconductorAnalyzer" in spec.read_text(encoding="utf-8")
