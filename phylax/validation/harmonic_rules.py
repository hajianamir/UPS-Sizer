"""Passive-filter validation rules layered over Pydantic input validation."""
def validate_harmonic(results:dict|None)->tuple[list[str],list[str]]:
    if results is None:return ["Run harmonic filter design before export."],[]
    warnings=list(results.get("warnings",[]))
    if not results.get("tuning_present"):warnings.append("The selected tuning harmonic is absent from the spectrum.")
    if not results.get("pass"):warnings.append("Estimated PCC distortion exceeds one or more selected limits.")
    return [],warnings
