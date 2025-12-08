from typing import Dict, Optional, List
from datetime import datetime, timedelta
from alpaca.data.historical import OptionHistoricalDataClient
from alpaca.trading.client import TradingClient
from alpaca.trading.enums import ContractType
from alpaca.data.requests import OptionChainRequest

def find_optimal_option_purchase(
    trading_client: TradingClient,
    option_data_client: OptionHistoricalDataClient,
    symbol: str,
    target_investment: float,
    min_months: int = 6,
    max_months: int = 12,
    ideal_months: int = 9,
    option_type: ContractType = ContractType.CALL,
    price_weight: float = 0.7,
    expiration_weight: float = 0.3,
    stock_client: Optional = None,
    current_price: Optional[float] = None
) -> Optional[Dict]:
    """
    Find the optimal option purchase based on target investment and expiration preferences.
    
    Args:
        trading_client: Alpaca trading client
        option_data_client: Alpaca options data client
        symbol: The underlying symbol (e.g., 'SPY')
        target_investment: Target investment amount in USD
        min_months: Minimum months to expiration
        max_months: Maximum months to expiration
        ideal_months: Ideal months to expiration
        option_type: CALL or PUT
        price_weight: Weight for price matching (default: 0.7)
        expiration_weight: Weight for expiration matching (default: 0.3)
    
    Returns:
        Dictionary with optimal option recommendation, or None if no suitable option found
    """
    try:
        # Calculate date range for expiration
        today = datetime.now().date()
        min_date = today + timedelta(days=min_months * 30)  # Approximate
        max_date = today + timedelta(days=max_months * 30)
        ideal_date = today + timedelta(days=ideal_months * 30)
        
        # Get current stock price if not provided
        if current_price is None and stock_client:
            try:
                from alpaca.data.requests import StockLatestTradeRequest
                
                trade_request = StockLatestTradeRequest(symbol_or_symbols=symbol)
                trade_data = stock_client.get_stock_latest_trade(trade_request)
                
                if symbol in trade_data:
                    current_price = float(trade_data[symbol].price)
            except Exception as e:
                print(f"Error getting current price: {str(e)}")
                # Continue without current price - we can still evaluate options
        
        # Get option chain
        chain_request = OptionChainRequest(
            underlying_symbol=symbol,
            expiration_date_gte=min_date,
            expiration_date_lte=max_date,
            root_symbol=symbol,
            type=option_type
        )
        
        try:
            option_chains = option_data_client.get_option_chains(chain_request)
        except Exception as e:
            print(f"Error fetching option chain: {str(e)}")
            return None
        
        if not option_chains or len(option_chains) == 0:
            return None
        
        best_option = None
        best_score = float('inf')
        
        # Evaluate each option contract
        for chain in option_chains:
            for option in chain:
                try:
                    # Get option quote
                    from alpaca.data.requests import OptionLatestQuoteRequest
                    
                    quote_request = OptionLatestQuoteRequest(
                        symbols_or_symbols=[option.symbol]
                    )
                    
                    try:
                        quotes = option_data_client.get_option_latest_quote(quote_request)
                        if option.symbol not in quotes:
                            continue
                        
                        quote = quotes[option.symbol]
                        ask_price = float(quote.ask) if quote.ask else None
                        bid_price = float(quote.bid) if quote.bid else None
                        
                        if not ask_price or ask_price <= 0:
                            continue
                        
                        # Calculate how many contracts we can buy
                        contracts_per_100 = target_investment / (ask_price * 100)
                        quantity = max(1, int(contracts_per_100))
                        total_cost = quantity * ask_price * 100
                        
                        # Calculate price match score (lower is better)
                        price_diff = abs(total_cost - target_investment)
                        price_score = price_diff / target_investment  # Normalized
                        
                        # Calculate expiration match score (lower is better)
                        expiration_date = option.expiration_date
                        days_to_exp = (expiration_date - today).days
                        ideal_days = (ideal_date - today).days
                        exp_diff = abs(days_to_exp - ideal_days)
                        max_possible_diff = (max_date - min_date).days
                        expiration_score = exp_diff / max_possible_diff if max_possible_diff > 0 else 0
                        
                        # Combined score
                        combined_score = (price_weight * price_score) + (expiration_weight * expiration_score)
                        
                        if combined_score < best_score:
                            best_score = combined_score
                            best_option = {
                                'symbol': option.symbol,
                                'strike_price': float(option.strike_price),
                                'expiration_date': expiration_date.isoformat() if isinstance(expiration_date, datetime) else str(expiration_date),
                                'option_type': option_type.value,
                                'quantity': quantity,
                                'option_price': ask_price,
                                'bid_price': bid_price,
                                'ask_price': ask_price,
                                'total_cost': total_cost,
                                'current_price': current_price,
                                'score': combined_score,
                                'price_score': price_score,
                                'expiration_score': expiration_score
                            }
                    
                    except Exception as e:
                        # Skip this option if quote fails
                        continue
                
                except Exception as e:
                    # Skip this option if processing fails
                    continue
        
        return best_option
    
    except Exception as e:
        print(f"Error in find_optimal_option_purchase: {str(e)}")
        return None

def format_option_recommendation(recommendation: Optional[Dict]) -> str:
    """
    Format an option recommendation into a readable message.
    
    Args:
        recommendation: Dictionary from find_optimal_option_purchase() or None
    
    Returns:
        Formatted string message
    """
    if recommendation is None:
        return "\n❌ No suitable option found matching criteria"
    
    lines = []
    option_type = recommendation.get('option_type', 'UNKNOWN')
    type_emoji = "📈" if option_type == "CALL" else "📉"
    type_name = "CALL" if option_type == "CALL" else "PUT"
    
    lines.append(f"\n{type_emoji} Best {type_name} Option Recommendation")
    lines.append("=" * 30)
    lines.append(f"Symbol: {recommendation['symbol']}")
    lines.append(f"Strike: ${recommendation['strike_price']:.2f}")
    if recommendation.get('current_price'):
        lines.append(f"Current Price: ${recommendation['current_price']:.2f}")
    lines.append(f"Expiration: {recommendation['expiration_date']}")
    lines.append(f"Option Price: ${recommendation['option_price']:.2f}")
    
    if recommendation.get('bid_price'):
        lines.append(f"Bid/Ask: ${recommendation['bid_price']:.2f} / ${recommendation['ask_price']:.2f}")
    
    lines.append(f"Quantity: {recommendation['quantity']} contract(s)")
    lines.append(f"Total Cost: ${recommendation['total_cost']:.2f}")
    lines.append(f"Score: {recommendation.get('score', 0):.4f} (lower is better)")
    
    return "\n".join(lines)

