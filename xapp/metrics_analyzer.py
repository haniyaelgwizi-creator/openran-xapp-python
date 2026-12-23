from xapp.config import CONGESTION_THRESHOLD
from xapp.kpi import KPI


class MetricsAnalyzer:
    def __init__(self):
        self.threshold = CONGESTION_THRESHOLD

    def is_congested(self, kpi: KPI):
        return kpi.get_load() > self.threshold
