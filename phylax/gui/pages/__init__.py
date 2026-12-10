"""Navigation-shell module pages (UPS page embeds the frozen MainWindow)."""
from .base import ModulePage
from .charger_page import ChargerPage
from .generator_page import GeneratorPage
from .solar_page import SolarPage

__all__ = ["ChargerPage", "GeneratorPage", "ModulePage", "SolarPage"]
