"""ATS screen validation rules layered over Pydantic input validation."""
def validate_ats(results:dict|None)->tuple[list[str],list[str]]:
    if results is None:return ["Run ATS sizing before export."],[]
    warnings=list(results.get("warnings",[]))
    if not results.get("wcr_pass"):warnings.append("Available fault current exceeds this generic catalog WCR.")
    return [],warnings
