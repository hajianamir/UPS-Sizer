"""Cable screen validation rules layered over Pydantic input validation."""
def validate_cable(results:dict|None)->tuple[list[str],list[str]]:
    if results is None:return ["Run cable sizing before export."],[]
    errors=[]; warnings=list(results.get("warnings",[]))
    if results.get("no_standard_size_available"):warnings.append("No standard cable meets all checks; do not treat fallback size as acceptable.")
    if results.get("starting_pass") is False:warnings.append("Motor-starting terminal voltage fails the user criterion.")
    return errors,warnings
