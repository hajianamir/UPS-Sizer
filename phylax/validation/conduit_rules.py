"""Conduit screen validation rules layered over Pydantic input validation."""
def validate_conduit(results: dict | None) -> tuple[list[str], list[str]]:
    if results is None:
        return ["Run conduit sizing before export."], []
    errors: list[str] = []
    warnings = list(results.get("warnings", []))
    if results.get("no_standard_size_available"):
        warnings.append("No standard conduit meets the fill limit; split circuits across parallel runs.")
    if results.get("jam_risk"):
        warnings.append("3-conductor jamming zone detected; verify upsizing before export/issue.")
    if results.get("bend_ok") is False:
        warnings.append("Cumulative bend angle exceeds 360° between pull points.")
    return errors, warnings
