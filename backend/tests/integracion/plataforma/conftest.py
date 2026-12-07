"""Fixtures del publicador. El bus, la cola de copia y el stream están en tests/integracion/."""

import os

# Antes de importar el handler: Tracer y Metrics leen su configuración al crearse.
os.environ["POWERTOOLS_TRACE_DISABLED"] = "true"
os.environ["POWERTOOLS_METRICS_NAMESPACE"] = "finanzas-test"
