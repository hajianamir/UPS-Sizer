"""Cable tray screen validation rules layered over Pydantic input validation."""
def validate_cable_tray(results: dict | None) -> tuple[list[str], list[str]]:
    if results is None:
        return ["Run cable tray sizing before export."], []
    errors: list[str] = []
    warnings = list(results.get("warnings", []))
    if results.get("geom_pass") is False:
        warnings.append("No catalog tray meets fill/width requirements; split cables across parallel trays.")
    if results.get("swl_pass") is False:
        warnings.append("Design load exceeds highest catalog SWL at entered span; reduce support spacing.")
    return errors, warnings
