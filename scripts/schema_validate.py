#!/usr/bin/env python3
"""
Schema Validator
Validates JSON data against JSON schemas.
"""

import json
import os
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple
import jsonschema
from jsonschema import validate, ValidationError


class SchemaValidator:
    """Validates JSON against schemas."""

    def __init__(self, schemas_dir: str):
        """
        Initialize schema validator.

        Args:
            schemas_dir: Directory containing JSON schema files
        """
        self.schemas_dir = Path(schemas_dir).resolve()
        self.schemas = {}
        self._load_schemas()

    def _load_schemas(self):
        """Load all JSON schemas from directory."""
        for schema_file in self.schemas_dir.glob("*.schema.json"):
            try:
                with open(schema_file, 'r') as f:
                    schema = json.load(f)
                    name = schema_file.stem.replace('.schema', '')
                    self.schemas[name] = schema
            except Exception as e:
                print(f"Warning: Failed to load schema {schema_file}: {e}")

    def validate(self, data: Dict, schema_name: str) -> Tuple[bool, List[str]]:
        """
        Validate data against a schema.

        Args:
            data: Data to validate
            schema_name: Name of schema (without .schema.json)

        Returns:
            Tuple of (is_valid, list_of_errors)
        """
        schema = self.schemas.get(schema_name)
        if not schema:
            return False, [f"Schema not found: {schema_name}"]

        try:
            validate(instance=data, schema=schema)
            return True, []
        except ValidationError as e:
            return False, [self._format_error(e)]
        except Exception as e:
            return False, [f"Validation error: {str(e)}"]

    def _format_error(self, error: ValidationError) -> str:
        """Format validation error for readability."""
        path = " -> ".join(str(p) for p in error.absolute_path) if error.absolute_path else "root"
        return f"{path}: {error.message}"

    def validate_market_report(self, report: Dict) -> Tuple[bool, List[str]]:
        """Validate market report."""
        return self.validate(report, "market_report")

    def validate_trade_plan(self, plan: Dict) -> Tuple[bool, List[str]]:
        """Validate trade plan."""
        return self.validate(plan, "trade_plan")

    def validate_order_ticket(self, ticket: Dict) -> Tuple[bool, List[str]]:
        """Validate order ticket."""
        return self.validate(ticket, "order_ticket")

    def validate_execution_receipt(self, receipt: Dict) -> Tuple[bool, List[str]]:
        """Validate execution receipt."""
        return self.validate(receipt, "execution_receipt")

    def validate_risk_check(self, risk_check: Dict) -> Tuple[bool, List[str]]:
        """Validate risk check result."""
        return self.validate(risk_check, "risk_check")

    def validate_all(self, data: Dict) -> Dict[str, Tuple[bool, List[str]]]:
        """Validate data against all schemas."""
        results = {}
        for name, schema in self.schemas.items():
            try:
                validate(instance=data, schema=schema)
                results[name] = (True, [])
            except ValidationError as e:
                results[name] = (False, [self._format_error(e)])
            except Exception:
                results[name] = (False, ["Validation failed"])
        return results


def create_schema_validator(schemas_dir: str) -> SchemaValidator:
    """Factory function to create SchemaValidator."""
    return SchemaValidator(schemas_dir)


if __name__ == "__main__":
    # Test validator
    schemas_dir = Path(__file__).parent.parent / "schemas"
    validator = create_schema_validator(str(schemas_dir))
    print("SchemaValidator initialized")
    print(f"Loaded schemas: {list(validator.schemas.keys())}")

    # Test with sample data
    sample_report = {
        "report_id": "report_20261210_101500_EURUSD",
        "created_at_utc": "2026-12-10T10:15:00Z",
        "symbol": "EURUSD",
        "asset_class": "forex",
        "broker_symbol": "EURUSD",
        "current_price": {"bid": 1.08799, "ask": 1.08803, "mid": 1.08801, "timestamp_utc": "2026-12-10T10:15:00Z"},
        "spread": {"pips": 0.4, "points": 4, "raw": 0.00004},
        "session": "london",
        "market_status": "open",
        "data_sources": ["MT5"],
        "timeframes": {"higher": ["D1", "H4"], "intraday": ["H1", "M15"], "execution": ["M5", "M1"]},
        "higher_timeframe_bias": {"direction": "bullish", "strength": "moderate", "key_levels": [], "notes": ""},
        "intraday_bias": {"direction": "bullish", "strength": "moderate", "structure": "trending", "notes": ""},
        "trend_analysis": {"primary_trend": "up", "trend_strength": "moderate", "adx_if_available": None, "notes": ""},
        "market_structure": {"structure_type": "higher_highs_higher_lows", "swing_highs": [], "swing_lows": [], "break_of_structure": False, "notes": ""},
        "support_levels": [],
        "resistance_levels": [],
        "liquidity_zones": [],
        "volatility_analysis": {"atr_pips": 15, "atr_percent": 0.1, "volatility_regime": "normal", "expected_range_pips": 30, "notes": ""},
        "news_risk": {"upcoming_events": [], "blackout_active": False, "high_impact_events": 0, "notes": ""},
        "macro_context": {"dxy_trend": "neutral", "yield_curve": "normal", "risk_sentiment": "neutral", "central_bank_bias": "neutral", "notes": ""},
        "correlation_context": {"correlated_symbols": [], "correlation_strength": "moderate", "divergence_notes": ""},
        "time_machine_results": {"available": False, "sample_size": 0, "similar_setups": 0, "win_rate": 0, "avg_r": 0, "max_adverse_excursion": 0, "max_favorable_excursion": 0, "time_to_target_estimate": "N/A", "failure_conditions": [], "limitations": "", "verdict": "N/A"},
        "setup_candidates": [],
        "no_trade_conditions": [],
        "confidence_score": 0.5,
        "recommendation": "WAIT",
        "notes": ""
    }

    valid, errors = validator.validate_market_report(sample_report)
    print(f"Market report validation: {'PASS' if valid else 'FAIL'}")
    if errors:
        for e in errors:
            print(f"  - {e}")