"""Cuánto vive una lápida (ADR 0017 y 0018): más que cualquier reintento automático de AWS
(Streams 24 h, EventBridge 24 h, Lambda asíncrona 6 h). Un evento más atrasado (reprocesado a mano
desde una cola de fallidos) podría resucitar lo borrado: no se reprocesa sin revisarlo."""

from datetime import timedelta

VIDA_DE_UNA_LAPIDA = timedelta(days=30)
