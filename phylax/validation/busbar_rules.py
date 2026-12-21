"""Busbar screen validation rules layered over Pydantic input validation."""
def validate_busbar(results: dict | None) -> tuple[list[str], list[str]]:
    if results is None:
        return ["Run busbar sizing before export."], []
    errors: list[str] = []
    warnings = list(results.get("warnings", []))
    if results.get("meets_amp") is False:
        warnings.append("Derated continuous current rating is below required rated current.")
    if results.get("meets_sc") is False:
        warnings.append("Busbar cross-section fails short-circuit adiabatic thermal withstand check.")
    if results.get("meets_mech") is False:
        warnings.append("Electrodynamic bending stress exceeds material yield screening limit.")
    return errors, warnings
