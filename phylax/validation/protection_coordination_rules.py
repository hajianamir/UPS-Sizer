"""Protection coordination screen validation rules layered over Pydantic validation."""
def validate_protection_coordination(results: dict | None) -> tuple[list[str], list[str]]:
    if results is None:
        return ["Run protection coordination before export."], []
    errors: list[str] = []
    warnings = list(results.get("warnings", []))
    if results.get("crossing_detected"):
        warnings.append("TCC curve crossing detected; upstream trips before downstream inside fault range.")
    elif results.get("cti_pass") is False:
        warnings.append("Minimum CTI is below required IEEE 242 / user coordination margin.")
    if results.get("icu_ok") is False:
        warnings.append("Maximum fault current exceeds breaker interrupting capacity (Icu).")
    return errors, warnings
