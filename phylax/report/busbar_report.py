from .electrical_screening import build_screening_excel, build_screening_pdf


def export_busbar_report(path, fmt, results):
    return build_screening_pdf(path, "Busbar Sizing", results) if fmt == "pdf" else build_screening_excel(path, "Busbar Sizing", results)
