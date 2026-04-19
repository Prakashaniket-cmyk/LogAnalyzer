"""Production-ready PSR analyzer package.
Expose a small public API for calling from a CLI or other automation.
"""
from .core.analyzer import analyze_plugin_logs, analyze_procedure_logs
from .export.exporter import export_to_excel
from .config import *

__all__ = ['analyze_plugin_logs', 'analyze_procedure_logs', 'export_to_excel']
