"""Ground grid screen validation rules layered over Pydantic input validation."""
def validate_ground_grid(results: dict | None) -> tuple[list[str], list[str]]:
    if results is None:
        return ["Run ground grid sizing before export."], []
    errors: list[str] = []
    warnings = list(results.get("warnings", []))
    if results.get("cond_pass") is False:
        warnings.append("Required thermal conductor area exceeds catalog range.")
    if results.get("touch_pass") is False:
        warnings.append("Mesh voltage exceeds tolerable touch voltage limit.")
    if results.get("step_pass") is False:
        warnings.append("Step voltage exceeds tolerable step voltage limit.")
    return errors, warnings
