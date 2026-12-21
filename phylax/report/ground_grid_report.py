from .electrical_screening import build_screening_excel, build_screening_pdf


def export_ground_grid_report(path, fmt, results):
    return build_screening_pdf(path, "Ground Grid Sizing", results) if fmt == "pdf" else build_screening_excel(path, "Ground Grid Sizing", results)
