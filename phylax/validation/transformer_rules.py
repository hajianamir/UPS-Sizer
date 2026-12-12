"""Transformer screen validation rules layered over Pydantic input validation."""
def validate_transformer(results:dict|None)->tuple[list[str],list[str]]:
    if results is None:return ["Run transformer sizing before export."],[]
    warnings=list(results.get("warnings",[]))
    if results.get("special_transformer_required"):warnings.append("The harmonic K-factor exceeds the standard rating list.")
    return [],warnings
