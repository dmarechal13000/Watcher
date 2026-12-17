"""Optional telemetry (OpenTelemetry): process metrics and the duration of the scheduled jobs. Nothing else is sent.
Off unless WATCHER_TELEMETRY=1. The endpoint comes from OTEL_EXPORTER_OTLP_ENDPOINT."""
import logging
import os

logger = logging.getLogger('watcher.common')

_job_duration = None
_job_runs = None


def setup_telemetry():
    global _job_duration, _job_runs
    if _job_duration is not None:
        return
    if os.environ.get('WATCHER_TELEMETRY', '0') != '1':
        return
    try:
        from opentelemetry import metrics
        from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
        from opentelemetry.instrumentation.system_metrics import SystemMetricsInstrumentor
        from opentelemetry.sdk.metrics import MeterProvider
        from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
        from opentelemetry.sdk.resources import Resource

        reader = PeriodicExportingMetricReader(OTLPMetricExporter(), export_interval_millis=15000)
        resource = Resource.create({'service.name': os.environ.get('OTEL_SERVICE_NAME', 'watcher')})
        metrics.set_meter_provider(MeterProvider(resource=resource, metric_readers=[reader]))
        SystemMetricsInstrumentor().instrument()

        meter = metrics.get_meter('watcher')
        _job_duration = meter.create_histogram('watcher.job.duration', unit='s', description='Duration of a scheduled job')
        _job_runs = meter.create_counter('watcher.job.runs', description='Scheduled job passes')
        logger.info('Telemetry enabled (metrics only)')
    except Exception as exc:  # telemetry must never prevent Watcher from starting
        logger.warning(f'Telemetry could not start: {exc}')


def record_job(key, failed, duration):
    if _job_duration is None:
        return
    try:
        attrs = {'job_key': key, 'status': 'failed' if failed else 'ok'}
        _job_duration.record(duration, attrs)
        _job_runs.add(1, attrs)
    except Exception:
        pass