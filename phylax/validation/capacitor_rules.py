"""Capacitor bank screen validation rules layered over Pydantic validation."""
def validate_capacitor(results:dict|None)->tuple[list[str],list[str]]:
    if results is None:return ["Run capacitor sizing before export."],[]
    warnings=list(results.get("warnings",[]))
    if results.get("resonance_risk"):warnings.append("Harmonic resonance risk requires detuning or a study.")
    if not results.get("ieee18_pass"):warnings.append("At least one IEEE 18 screening limit is exceeded.")
    return [],warnings
