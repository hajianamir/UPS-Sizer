from .electrical_screening import build_screening_excel, build_screening_pdf

def export_cable_report(path, fmt, results):
    return build_screening_pdf(path,"Cable Sizing",results) if fmt=="pdf" else build_screening_excel(path,"Cable Sizing",results)
