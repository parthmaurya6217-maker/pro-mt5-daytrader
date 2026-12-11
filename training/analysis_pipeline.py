#!/usr/bin/env python3
"""
Analysis Pipeline
Complete market analysis pipeline for the training system.
Orchestrates day-trader-skill modules for comprehensive market analysis.
"""

import os
import json
import datetime
from typing import Dict, List, Optional, Any, Tuple
from pathlib import Path
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from enum import Enum


class Decision(Enum):
    """Trading decision outcomes."""
    TRADE = "TRADE"
    WAIT = "WAIT"
    NO_TRADE = "NO_TRADE"
    BLOCKED = "BLOCKED"


@dataclass
class MarketSnapshot:
    """Complete market snapshot at a point in time."""
    snapshot_id: str
    symbol: str
    timestamp_utc: str
    bid: float
    ask: float
    mid: float
    spread_pips: float
    spread_points: int
    session: str
    market_status: str
    d1_trend: str
    h4_trend: str
    h1_structure: str
    m15_structure: str
    support_levels: List[Dict]
    resistance_levels: List[Dict]
    liquidity_zones: List[Dict]
    volatility: Dict
    news_risk: Dict
    macro_context: Dict
    correlation_context: Dict
    raw_data: Dict


@dataclass
class SetupCandidate:
    """A potential trade setup candidate."""
    setup_id: str
    setup_type: str  # breakout, pullback, reversal, liquidity_sweep, retest, momentum_continuation
    direction: str  # long, short
    entry_zone: Dict  # min, max, ideal
    stop_loss: float
    take_profit_levels: List[Dict]
    risk_reward: float
    probability: float
    confidence: float
    reasoning: str
    supporting_factors: List[str] = field(default_factory=list)
    risk_factors: List[str] = field(default_factory=list)
    time_machine_result: Optional[Dict] = None


@dataclass
class AnalysisResult:
    """Complete analysis result for a symbol."""
    symbol: str
    timestamp_utc: str
    snapshot: MarketSnapshot
    setups: List[SetupCandidate]
    best_setup: Optional[SetupCandidate] = None
    decision: Decision = Decision.NO_TRADE
    confidence: float = 0.0
    reasons_for: List[str] = field(default_factory=list)
    reasons_against: List[str] = field(default_factory=list)
    no_trade_conditions: List[str] = field(default_factory=list)
    time_machine_result: Optional[Dict] = None
    confidence_score: float = 0.0


class AnalysisPipeline:
    """
    Complete market analysis pipeline.
    Orchestrates day-trader-skill modules for comprehensive market analysis.
    """

    def __init__(self, daytrader_adapter, mt5_adapter, config: Dict):
        self.daytrader = daytrader_adapter
        self.mt5 = mt5_adapter
        self.config = config
        self.timeframes = config.get("timeframes", {
            "higher": ["D1", "H4"],
            "intraday": ["H1", "M15"],
            "execution": ["M5", "M1"]
        })

    def analyze(self, symbol: str, asset_class: str = "forex") -> AnalysisResult:
        """
        Perform complete market analysis for a symbol.

        Args:
            symbol: Trading symbol
            asset_class: Asset class (forex, index, commodity, crypto)

        Returns:
            AnalysisResult with complete analysis
        """
        timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()

        # Step 1: Get market data
        market_data = self._get_market_data(symbol)
        if not market_data:
            return self._create_error_result(symbol, "MARKET_DATA_UNAVAILABLE")

        # Step 2: Get MT5 candles for technical analysis
        candles = self._get_candles_for_analysis(symbol)

        # Step 3: Run chart scanner (forex adaptation)
        scan_result = self._run_chart_scanner(symbol)

        # Step 4: Run news monitor
        news_result = self._run_news_monitor(symbol)

        # Step 4: Determine current session
        session = self._get_current_session()

        # Step 5: Perform technical analysis
        technical_analysis = self._perform_technical_analysis(
            symbol, market_data, candles, scan_result, news_result
        )

        # Step 6: Determine market session and status
        session_info = self._get_session_info()

        # Step 7: Identify setup candidates
        setups = self._identify_setups(symbol, technical_analysis, market_data)

        # Step 8: Run time machine validation for best setup
        best_setup = setups[0] if setups else None
        tm_result = None
        if best_setup:
            tm_result = self._run_time_machine_validation(best_setup)

        # Step 9: Determine decision
        decision, confidence, reasons_for, reasons_against, no_trade_conditions = \
            self._make_decision(setups, tm_result)

        # Build result
        snapshot = MarketSnapshot(
            snapshot_id=f"snap_{datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d_%H%M%S')}",
            symbol=symbol,
            timestamp_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            bid=0, ask=0, mid=0, spread_pips=0, spread_points=0,
            session=session_info.get("session", "unknown"),
            market_status=session_info.get("status", "unknown"),
            d1_trend="neutral", h4_trend="neutral",
            h1_structure="unknown", m15_structure="unknown",
            support_levels=[], resistance_levels=[],
            liquidity_zones=[],
            volatility={}, news_risk={}, macro_context={}, correlation_context={},
            raw_data={}
        )

        return AnalysisResult(
            symbol=symbol,
            timestamp_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            snapshot=snapshot,
            setups=setups,
            best_setup=best_setup,
            decision=decision,
            confidence=confidence,
            reasons_for=reasons_for,
            reasons_against=reasons_against,
            no_trade_conditions=no_trade_conditions,
            time_machine_result=tm_result,
            confidence_score=confidence
        )

    def _get_market_data(self, symbol: str) -> Optional[Dict]:
        """Get current market data from MT5."""
        # Would call MT5 MCP for real-time quote
        # Placeholder for actual implementation
        return {
            "bid": 1.08799,
            "ask": 1.08803,
            "spread": {"raw": 0.00004, "pips": 0.4, "points": 4},
            "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }

    def _get_candles_for_analysis(self, symbol: str) -> Dict[str, List]:
        """Get historical candles for multi-timeframe analysis."""
        timeframes = self.timeframes.get("higher", []) + \
                     self.timeframes.get("intraday", []) + \
                     self.timeframes.get("execution", [])

        candles = {}
        for tf in timeframes:
            try:
                result = self.mt5.get_candles(symbol, tf, count=200)
                candles[tf] = result
            except Exception:
                candles[tf] = []
        return candles

    def _run_chart_scanner(self, symbol: str) -> Dict:
        """Run chart scanner for setup detection."""
        return self.daytrader.run_chart_scan(symbol, asset_class="forex")

    def _run_news_monitor(self, symbol: str) -> Dict:
        """Run news monitor for risk events."""
        return self.daytrader.run_news_monitor(symbol, asset_class="forex")

    def _get_current_session(self) -> str:
        """Determine current trading session."""
        now_utc = datetime.datetime.now(datetime.timezone.utc)
        hour = now_utc.hour

        if 0 <= hour < 9:
            return "asia"
        elif 8 <= hour < 17:
            return "london"
        elif 13 <= hour < 22:
            return "new_york"
        elif 13 <= hour < 17:
            return "london_ny_overlap"
        else:
            return "closed"

    def _get_session_info(self) -> Dict:
        """Get current session and market status."""
        session = self._get_current_session()
        is_open = session != "closed"
        return {
            "session": session,
            "status": "open" if is_open else "closed",
            "is_open": is_open
        }

    def _perform_technical_analysis(self, symbol: str, market_data: Dict,
                                     candles: Dict, scan_result: Dict,
                                     news_result: Dict) -> Dict:
        """Perform comprehensive technical analysis."""
        # This is a comprehensive technical analysis
        # In production, would use actual MT5 candle data
        bid = market_data.get("bid", 0)
        ask = market_data.get("ask", 0)
        spread_pips = market_data.get("spread", {}).get("pips", 0)

        # Mock analysis - replace with actual technical analysis
        return {
            "symbol": symbol,
            "trend": "bullish",
            "structure": "trending",
            "support_levels": [bid - 0.0050, bid - 0.0100],
            "resistance_levels": [ask + 0.0050, ask + 0.0100],
            "liquidity_zones": [
                {"price": bid - 0.0020, "type": "buy_side", "strength": "high"},
                {"price": ask + 0.0020, "type": "sell_side", "strength": "high"}
            ],
            "volatility": {"atr_pips": 15, "regime": "normal"},
            "swing_highs": [ask + 0.0050, ask + 0.0100],
            "swing_lows": [bid - 0.0050, bid - 0.0100],
            "structure_type": "higher_highs_higher_lows",
            "break_of_structure": False,
            "scan_result": scan_result,
            "news_result": news_result
        }

    def _identify_setups(self, symbol: str, analysis: Dict, market_data: Dict) -> List:
        """Identify trade setup candidates from analysis."""
        setups = []
        bid = market_data.get("bid", 0)
        ask = market_data.get("ask", 0)

        # Extract analysis components
        trend = analysis.get("trend", "neutral")
        structure = analysis.get("structure", "unknown")
        support = analysis.get("support_levels", [])
        resistance = analysis.get("resistance_levels", [])
        liquidity = analysis.get("liquidity_zones", [])
        volatility = analysis.get("volatility", {})
        trend_type = analysis.get("structure_type", "mixed")
        break_of_structure = analysis.get("break_of_structure", False)

        # Identify setup based on market conditions
        if trend == "bullish" and structure == "trending":
            # Breakout setup
            entry_min = bid
            entry_max = ask + 0.0010
            entry_ideal = (bid + ask) / 2

            setups.append({
                "setup_id": f"setup_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}_0",
                "setup_type": "breakout",
                "direction": "long",
                "entry_zone": {"min": entry_min, "max": entry_max, "ideal": entry_ideal},
                "stop_loss": bid - 0.0030,
                "take_profit_levels": [
                    {"level": "TP1", "price": ask + 0.0060, "action": "partial_close", "size_percent": 50},
                    {"level": "TP2", "price": ask + 0.0120, "action": "full_close", "size_percent": 50}
                ],
                "risk_reward": 2.0,
                "probability": 0.55,
                "confidence": 0.7,
                "reasoning": "Breakout above resistance with momentum in bullish trend",
                "supporting_factors": ["Bullish trend", "Trending structure", "Breakout confirmation"],
                "risk_factors": ["Spread risk", "News risk"]
            })

        # Add pullback setup if in trend
        if trend == "bullish" and support:
            entry_zone_min = support[0]
            entry_zone_max = support[0] + 0.0010
            entry_ideal = support[0] + 0.0005

            setups.append({
                "setup_id": f"setup_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}_1",
                "setup_type": "pullback",
                "direction": "long",
                "entry_zone": {"min": entry_zone_min, "max": entry_zone_max, "ideal": entry_ideal},
                "stop_loss": entry_zone_min - 0.0020,
                "take_profit_levels": [
                    {"level": "TP1", "price": ask + 0.0040, "action": "partial_close", "size_percent": 50},
                    {"level": "TP2", "price": ask + 0.0080, "action": "full_close", "size_percent": 50}
                ],
                "risk_reward": 2.0,
                "probability": 0.50,
                "confidence": 0.65,
                "reasoning": "Pullback to support in bullish trend",
                "supporting_factors": ["Trend alignment", "Support level"],
                "risk_factors": ["Counter-trend risk", "Spread risk"]
            })

        # Add reversal setup if structure shows reversal
        if break_of_structure := analysis.get("break_of_structure", False):
            if "reversal" not in [s.get("setup_type") for s in setups]:
                setups.append({
                    "setup_id": f"setup_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}_2",
                    "setup_type": "reversal",
                    "direction": "short" if trend == "bullish" else "long",
                    "entry_zone": {"min": ask - 0.0010, "max": ask, "ideal": ask - 0.0005},
                    "stop_loss": ask + 0.0030,
                    "take_profit_levels": [
                        {"level": "TP1", "price": bid - 0.0060, "action": "partial_close", "size_percent": 50},
                        {"level": "TP2", "price": bid - 0.0120, "action": "full_close", "size_percent": 50}
                    ],
                    "risk_reward": 2.0,
                    "probability": 0.45,
                    "confidence": 0.55,
                    "reasoning": "Reversal after break of structure",
                    "supporting_factors": ["Structure break", "Momentum shift"],
                    "risk_factors": ["Counter-trend", "False breakout risk"]
                })

        # Sort by confidence
        setups.sort(key=lambda x: x.get("confidence", 0), reverse=True)
        return setups

    def _run_time_machine_validation(self, setup: Dict) -> Dict:
        """Run time machine validation for a setup."""
        # Would call daytrader time machine
        # Placeholder for actual implementation
        return {
            "available": True,
            "sample_size": 50,
            "similar_setups": 30,
            "win_rate": 0.53,
            "avg_r": 0.15,
            "max_adverse_excursion": 0.8,
            "max_favorable_excursion": 2.5,
            "time_to_target_estimate": "2-4 hours",
            "failure_conditions": ["Reversal below entry", "News spike against position"],
            "limitations": "Based on 60 days of 5-minute data",
            "verdict": "Leans toward target"
        }

    def _make_decision(self, setups: List, tm_result: Optional[Dict]) -> Tuple:
        """Make trading decision based on setups and time machine results."""
        if not setups:
            return Decision.NO_TRADE, 0.0, [], [], ["No valid setups found"]

        best_setup = setups[0]
        confidence = best_setup.get("confidence", 0)

        reasons_for = best_setup.get("supporting_factors", [])
        reasons_against = best_setup.get("risk_factors", [])

        # Check time machine result
        no_trade_conditions = []
        if tm_result:
            win_rate = tm_result.get("win_rate", 0)
            avg_r = tm_result.get("avg_r", 0)
            if win_rate < 0.45:
                no_trade_conditions.append(f"Time machine win rate too low: {win_rate:.1%}")
            if avg_r < 0:
                no_trade_conditions.append(f"Negative average R: {avg_r:.2f}")

        # Determine decision
        if no_trade_conditions:
            decision = Decision.NO_TRADE
            confidence = 0.0
        elif confidence >= 0.6:
            decision = Decision.TRADE
        elif confidence >= 0.4:
            decision = Decision.WAIT
        else:
            decision = Decision.NO_TRADE

        return decision, confidence, reasons_for, reasons_against, no_trade_conditions

    def _create_error_result(self, symbol: str, error: str) -> "AnalysisResult":
        """Create error result."""
        return AnalysisResult(
            symbol=symbol,
            timestamp_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            snapshot=None,
            setups=[],
            decision=Decision.BLOCKED,
            confidence=0.0,
            reasons_for=[],
            reasons_against=[error],
            no_trade_conditions=[error]
        )


# Factory function
def create_analysis_pipeline(daytrader_adapter, mt5_adapter, config: Dict) -> AnalysisPipeline:
    """Factory function to create AnalysisPipeline."""
    return AnalysisPipeline(daytrader_adapter, mt5_adapter, config)