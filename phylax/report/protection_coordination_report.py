from .electrical_screening import build_screening_excel, build_screening_pdf


def export_protection_coordination_report(path, fmt, results):
    return build_screening_pdf(path, "Protection Coordination", results) if fmt == "pdf" else build_screening_excel(path, "Protection Coordination", results)
