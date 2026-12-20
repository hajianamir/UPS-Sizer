from .electrical_screening import build_screening_excel, build_screening_pdf

def export_harmonic_report(path, fmt, results):
    return build_screening_pdf(path,"Harmonic Filter Sizing",results) if fmt=="pdf" else build_screening_excel(path,"Harmonic Filter Sizing",results)
