from .finrisk import FinancialRiskAgent
from .fraud import FraudDetectionAgent
from .cyber import CyberRiskAgent
from .audit import AuditObservationAgent
from .compliance import ComplianceMonitoringAgent

DOMAIN_AGENTS = [
    FinancialRiskAgent,
    FraudDetectionAgent,
    CyberRiskAgent,
    AuditObservationAgent,
    ComplianceMonitoringAgent,
]
