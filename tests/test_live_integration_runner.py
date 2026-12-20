from pathlib import Path


def test_live_integration_runner_compiles_without_invoking_external_services():
    script = Path(__file__).resolve().parents[1] / "scripts" / "live_darkmatter_integration.py"
    source = script.read_text(encoding="utf-8")
    compile(source, str(script), "exec")
