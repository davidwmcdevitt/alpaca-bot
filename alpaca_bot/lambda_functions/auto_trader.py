from typing import Dict, Optional, List
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import OrderRequest, MarketOrderRequest, LimitOrderRequest
from alpaca.trading.enums import OrderSide, TimeInForce
from datetime import datetime

def should_trade(market_change_percent: float, threshold: float = 0.6) -> Optional[str]:
    """
    Determine if we should trade based on market movement.
    
    Args:
        market_change_percent: Market change percentage (positive = up, negative = down)
        threshold: Threshold percentage for triggering trades (default: 0.6%)
    
    Returns:
        'CALL' if should buy call, 'PUT' if should buy put, None otherwise
    """
    if market_change_percent <= -threshold:
        return 'CALL'  # Market down, buy calls (bullish bet on recovery)
    elif market_change_percent >= threshold:
        return 'PUT'   # Market up, buy puts (bearish bet on pullback)
    else:
        return None

def place_option_order(
    trading_client: TradingClient,
    option_symbol: str,
    quantity: int,
    order_type: str = 'market',
    limit_price: Optional[float] = None
) -> Dict:
    """
    Place an order for an options contract.
    
    Args:
        trading_client: Alpaca trading client
        option_symbol: The option contract symbol
        quantity: Number of contracts to buy
        order_type: 'market' or 'limit' (default: 'market')
        limit_price: Limit price for limit orders (required if order_type='limit')
    
    Returns:
        Dictionary with order details
    """
    try:
        # Prepare order request
        if order_type.lower() == 'market':
            order_data = MarketOrderRequest(
                symbol=option_symbol,
                qty=quantity,
                side=OrderSide.BUY,
                time_in_force=TimeInForce.DAY
            )
        elif order_type.lower() == 'limit':
            if limit_price is None:
                raise ValueError("limit_price required for limit orders")
            order_data = LimitOrderRequest(
                symbol=option_symbol,
                qty=quantity,
                side=OrderSide.BUY,
                time_in_force=TimeInForce.DAY,
                limit_price=limit_price
            )
        else:
            raise ValueError(f"Invalid order_type: {order_type}. Must be 'market' or 'limit'")
        
        # Submit order
        order = trading_client.submit_order(order_data)
        
        return {
            'status': 'success',
            'order_id': order.id,
            'symbol': order.symbol,
            'quantity': int(order.qty),
            'side': order.side.value,
            'order_type': order.type.value,
            'order_status': order.status.value,
            'submitted_at': order.submitted_at.isoformat() if order.submitted_at else None,
            'filled_avg_price': float(order.filled_avg_price) if order.filled_avg_price else None,
            'limit_price': float(order.limit_price) if hasattr(order, 'limit_price') and order.limit_price else None
        }
    
    except Exception as e:
        return {
            'status': 'error',
            'error': str(e),
            'symbol': option_symbol,
            'quantity': quantity
        }

def execute_auto_trade(
    trading_client: TradingClient,
    market_change_percent: float,
    call_option: Optional[Dict],
    put_option: Optional[Dict],
    threshold: float = 0.6,
    order_type: str = 'market',
    use_limit_price: bool = True
) -> Dict:
    """
    Execute automated trade based on market conditions.
    
    Args:
        trading_client: Alpaca trading client
        market_change_percent: Current market change percentage
        call_option: Best CALL option recommendation dictionary
        put_option: Best PUT option recommendation dictionary
        threshold: Movement threshold for triggering trades (default: 0.6%)
        order_type: 'market' or 'limit' (default: 'market')
        use_limit_price: If True and order_type='limit', use mid-point of bid/ask (default: True)
    
    Returns:
        Dictionary with trade execution details
    """
    result = {
        'trade_triggered': False,
        'market_change_percent': market_change_percent,
        'threshold': threshold,
        'reason': None,
        'order_details': None
    }
    
    # Determine if we should trade
    trade_action = should_trade(market_change_percent, threshold)
    
    if trade_action is None:
        result['reason'] = f"Market change ({market_change_percent:.2f}%) within threshold (±{threshold}%)"
        return result
    
    # Select the appropriate option
    if trade_action == 'CALL':
        if call_option is None:
            result['reason'] = "Market down but no CALL option recommendation available"
            return result
        selected_option = call_option
        result['reason'] = f"Market down {abs(market_change_percent):.2f}%, buying CALL (bullish)"
    else:  # PUT
        if put_option is None:
            result['reason'] = "Market up but no PUT option recommendation available"
            return result
        selected_option = put_option
        result['reason'] = f"Market up {market_change_percent:.2f}%, buying PUT (bearish)"
    
    result['trade_triggered'] = True
    result['option_type'] = trade_action
    result['selected_option'] = {
        'symbol': selected_option['symbol'],
        'strike_price': selected_option['strike_price'],
        'expiration_date': selected_option['expiration_date'],
        'quantity': selected_option['quantity'],
        'total_cost': selected_option['total_cost']
    }
    
    # Determine limit price if using limit orders
    limit_price = None
    if order_type.lower() == 'limit' and use_limit_price:
        if selected_option.get('bid_price') and selected_option.get('ask_price'):
            # Use mid-point of bid/ask
            limit_price = (selected_option['bid_price'] + selected_option['ask_price']) / 2
            limit_price = round(limit_price, 2)
        else:
            # Fallback to option_price
            limit_price = selected_option.get('option_price')
    
    # Place the order
    order_result = place_option_order(
        trading_client=trading_client,
        option_symbol=selected_option['symbol'],
        quantity=selected_option['quantity'],
        order_type=order_type,
        limit_price=limit_price
    )
    
    result['order_details'] = order_result
    
    return result

def format_trade_notification(trade_result: Dict) -> str:
    """Format the trade execution result into a readable message"""
    lines = []
    lines.append("\n🤖 Automated Trading Decision")
    lines.append("=" * 30)
    
    lines.append(f"Market Change: {trade_result['market_change_percent']:+.2f}%")
    lines.append(f"Threshold: ±{trade_result['threshold']}%")
    lines.append("")
    
    if not trade_result['trade_triggered']:
        lines.append(f"❌ No Trade Executed")
        lines.append(f"Reason: {trade_result['reason']}")
        return "\n".join(lines)
    
    lines.append(f"✅ Trade Triggered")
    lines.append(f"Reason: {trade_result['reason']}")
    lines.append("")
    
    if 'selected_option' in trade_result:
        opt = trade_result['selected_option']
        lines.append(f"Option: {opt['symbol']}")
        lines.append(f"Strike: ${opt['strike_price']:.2f}")
        lines.append(f"Expiration: {opt['expiration_date']}")
        lines.append(f"Quantity: {opt['quantity']} contract(s)")
        lines.append(f"Total Cost: ${opt['total_cost']:.2f}")
        lines.append("")
    
    if 'order_details' in trade_result and trade_result['order_details']:
        order = trade_result['order_details']
        lines.append("Order Details:")
        
        if order['status'] == 'success':
            lines.append(f"✅ Order Submitted Successfully")
            lines.append(f"Order ID: {order['order_id']}")
            lines.append(f"Status: {order['order_status']}")
            if order.get('filled_avg_price'):
                lines.append(f"Filled @ ${order['filled_avg_price']:.2f}")
        elif order['status'] == 'error':
            lines.append(f"❌ Order Failed")
            lines.append(f"Error: {order['error']}")
    
    return "\n".join(lines)

def get_account_info(trading_client: TradingClient) -> Dict:
    """
    Get account information to verify trading status and buying power.
    
    Returns:
        Dictionary with account details
    """
    try:
        account = trading_client.get_account()
        
        return {
            'account_number': account.account_number,
            'status': account.status.value,
            'buying_power': float(account.buying_power),
            'cash': float(account.cash),
            'portfolio_value': float(account.portfolio_value),
            'equity': float(account.equity),
            'trading_blocked': account.trading_blocked,
            'pattern_day_trader': account.pattern_day_trader
        }
    except Exception as e:
        return {
            'status': 'error',
            'error': str(e)
        }

def get_open_positions(trading_client: TradingClient) -> list:
    """
    Get all open positions with enhanced details.
    
    Returns:
        List of position dictionaries with profit calculations
    """
    try:
        positions = trading_client.get_all_positions()
        
        position_list = []
        for pos in positions:
            # Calculate profit percentage
            unrealized_plpc = float(pos.unrealized_plpc) * 100  # Convert to percentage
            
            position_list.append({
                'symbol': pos.symbol,
                'qty': int(pos.qty),
                'avg_entry_price': float(pos.avg_entry_price),
                'current_price': float(pos.current_price),
                'market_value': float(pos.market_value),
                'cost_basis': float(pos.cost_basis),
                'unrealized_pl': float(pos.unrealized_pl),
                'unrealized_plpc': unrealized_plpc,
                'side': pos.side.value
            })
        
        return position_list
    except Exception as e:
        print(f"Error getting positions: {str(e)}")
        return []

def check_stop_loss_triggers(
    trading_client: TradingClient,
    positions: list,
    stop_loss_threshold: float = -20.0
) -> List[Dict]:
    """
    Identify positions that have hit stop loss and should be sold immediately.
    
    Args:
        trading_client: Alpaca trading client
        positions: List of current positions
        stop_loss_threshold: Loss percentage threshold for stop loss (default: -20%)
    
    Returns:
        List of positions that should be stopped out
    """
    stop_loss_candidates = []
    
    for position in positions:
        if position['unrealized_plpc'] <= stop_loss_threshold:
            stop_loss_candidates.append({
                'symbol': position['symbol'],
                'qty': position['qty'],
                'current_price': position['current_price'],
                'avg_entry_price': position['avg_entry_price'],
                'unrealized_pl': position['unrealized_pl'],
                'unrealized_plpc': position['unrealized_plpc'],
                'reason': f"Position down {abs(position['unrealized_plpc']):.2f}% (stop loss: {abs(stop_loss_threshold)}%)"
            })
    
    return stop_loss_candidates

def stop_out_position(
    trading_client: TradingClient,
    symbol: str,
    quantity: int
) -> Dict:
    """
    Place a market order to immediately exit a position (stop loss).
    
    Args:
        trading_client: Alpaca trading client
        symbol: The option symbol to sell
        quantity: Number of contracts to sell
    
    Returns:
        Dictionary with order details
    """
    try:
        # Place market order to sell immediately
        order_data = MarketOrderRequest(
            symbol=symbol,
            qty=quantity,
            side=OrderSide.SELL,
            time_in_force=TimeInForce.DAY
        )
        
        order = trading_client.submit_order(order_data)
        
        return {
            'status': 'success',
            'order_id': order.id,
            'symbol': order.symbol,
            'quantity': int(order.qty),
            'side': order.side.value,
            'order_type': order.type.value,
            'time_in_force': order.time_in_force.value,
            'order_status': order.status.value,
            'submitted_at': order.submitted_at.isoformat() if order.submitted_at else None
        }
    
    except Exception as e:
        return {
            'status': 'error',
            'error': str(e),
            'symbol': symbol,
            'quantity': quantity
        }

def execute_stop_losses(
    trading_client: TradingClient,
    positions: list,
    stop_loss_threshold: float = -20.0
) -> Dict:
    """
    Execute stop losses for all positions below the threshold.
    
    Args:
        trading_client: Alpaca trading client
        positions: List of current positions
        stop_loss_threshold: Loss percentage threshold (default: -20%)
    
    Returns:
        Dictionary with stop loss execution results
    """
    result = {
        'stop_loss_triggered': False,
        'positions_evaluated': len(positions),
        'stop_loss_threshold': stop_loss_threshold,
        'stops_executed': [],
        'total_loss_prevented': 0.0
    }
    
    # Identify positions that need to be stopped out
    candidates = check_stop_loss_triggers(trading_client, positions, stop_loss_threshold)
    
    if not candidates:
        result['message'] = f"No positions below {abs(stop_loss_threshold)}% stop loss threshold"
        return result
    
    result['stop_loss_triggered'] = True
    result['positions_to_stop'] = len(candidates)
    
    # Execute market sell orders for each candidate
    for candidate in candidates:
        stop_result = stop_out_position(
            trading_client=trading_client,
            symbol=candidate['symbol'],
            quantity=candidate['qty']
        )
        
        stop_result['position_details'] = candidate
        result['stops_executed'].append(stop_result)
        result['total_loss_prevented'] += abs(candidate['unrealized_pl'])
    
    return result

def format_stop_loss_notification(stop_result: Dict) -> str:
    """Format the stop loss execution result into a readable message"""
    lines = []
    lines.append("\n🛑 Stop Loss Analysis")
    lines.append("=" * 30)
    
    lines.append(f"Positions Evaluated: {stop_result['positions_evaluated']}")
    lines.append(f"Stop Loss Threshold: {abs(stop_result['stop_loss_threshold'])}%")
    lines.append("")
    
    if not stop_result['stop_loss_triggered']:
        lines.append(f"✅ No Stop Losses Triggered")
        lines.append(f"Reason: {stop_result.get('message', 'All positions above threshold')}")
        return "\n".join(lines)
    
    lines.append(f"🛑 Stop Loss Triggered!")
    lines.append(f"Positions to Stop: {stop_result['positions_to_stop']}")
    lines.append(f"Total Loss: ${stop_result['total_loss_prevented']:,.2f}")
    lines.append("")
    
    for i, stop in enumerate(stop_result['stops_executed'], 1):
        lines.append(f"Position {i}:")
        
        if 'position_details' in stop:
            details = stop['position_details']
            lines.append(f"  Symbol: {details['symbol']}")
            lines.append(f"  Entry: ${details['avg_entry_price']:.2f}")
            lines.append(f"  Current: ${details['current_price']:.2f}")
            lines.append(f"  Loss: ${details['unrealized_pl']:,.2f} ({details['unrealized_plpc']:.2f}%)")
            lines.append(f"  Quantity: {details['qty']} contract(s)")
        
        lines.append("")
        
        if stop['status'] == 'success':
            lines.append(f"  ✅ STOP LOSS - Market Sell Executed")
            lines.append(f"  Order ID: {stop['order_id']}")
            lines.append(f"  Order Type: {stop['order_type']}")
            lines.append(f"  Status: {stop['order_status']}")
        elif stop['status'] == 'error':
            lines.append(f"  ❌ Stop Loss Failed")
            lines.append(f"  Error: {stop['error']}")
        
        lines.append("")
    
    return "\n".join(lines)

def check_profit_taking_opportunities(
    trading_client: TradingClient,
    positions: list,
    profit_threshold: float = 7.0
) -> List[Dict]:
    """
    Identify positions that have reached profit target and should be sold.
    
    Args:
        trading_client: Alpaca trading client
        positions: List of current positions
        profit_threshold: Profit percentage threshold for taking profits (default: 7%)
    
    Returns:
        List of positions that should be sold
    """
    profit_taking_candidates = []
    
    for position in positions:
        if position['unrealized_plpc'] >= profit_threshold:
            profit_taking_candidates.append({
                'symbol': position['symbol'],
                'qty': position['qty'],
                'current_price': position['current_price'],
                'avg_entry_price': position['avg_entry_price'],
                'unrealized_pl': position['unrealized_pl'],
                'unrealized_plpc': position['unrealized_plpc'],
                'reason': f"Position up {position['unrealized_plpc']:.2f}% (threshold: {profit_threshold}%)"
            })
    
    return profit_taking_candidates

def sell_position(
    trading_client: TradingClient,
    symbol: str,
    quantity: int,
    limit_price: float
) -> Dict:
    """
    Place a limit order to sell a position by end of day.
    
    Args:
        trading_client: Alpaca trading client
        symbol: The option symbol to sell
        quantity: Number of contracts to sell
        limit_price: Limit price for the sell order
    
    Returns:
        Dictionary with order details
    """
    try:
        # Place limit order to sell
        order_data = LimitOrderRequest(
            symbol=symbol,
            qty=quantity,
            side=OrderSide.SELL,
            time_in_force=TimeInForce.DAY,  # Good until end of day
            limit_price=limit_price
        )
        
        order = trading_client.submit_order(order_data)
        
        return {
            'status': 'success',
            'order_id': order.id,
            'symbol': order.symbol,
            'quantity': int(order.qty),
            'side': order.side.value,
            'order_type': order.type.value,
            'limit_price': float(order.limit_price),
            'time_in_force': order.time_in_force.value,
            'order_status': order.status.value,
            'submitted_at': order.submitted_at.isoformat() if order.submitted_at else None
        }
    
    except Exception as e:
        return {
            'status': 'error',
            'error': str(e),
            'symbol': symbol,
            'quantity': quantity
        }

def execute_profit_taking(
    trading_client: TradingClient,
    positions: list,
    profit_threshold: float = 7.0
) -> Dict:
    """
    Execute profit-taking for all positions above the threshold.
    
    Args:
        trading_client: Alpaca trading client
        positions: List of current positions
        profit_threshold: Profit percentage threshold (default: 7%)
    
    Returns:
        Dictionary with profit-taking execution results
    """
    result = {
        'profit_taking_triggered': False,
        'positions_evaluated': len(positions),
        'profit_threshold': profit_threshold,
        'sells_executed': [],
        'total_potential_profit': 0.0
    }
    
    # Identify positions ready for profit-taking
    candidates = check_profit_taking_opportunities(trading_client, positions, profit_threshold)
    
    if not candidates:
        result['message'] = f"No positions above {profit_threshold}% profit threshold"
        return result
    
    result['profit_taking_triggered'] = True
    result['positions_to_sell'] = len(candidates)
    
    # Execute sell orders for each candidate
    for candidate in candidates:
        # Use current price as limit (could adjust for slippage if needed)
        limit_price = candidate['current_price']
        
        sell_result = sell_position(
            trading_client=trading_client,
            symbol=candidate['symbol'],
            quantity=candidate['qty'],
            limit_price=limit_price
        )
        
        sell_result['position_details'] = candidate
        result['sells_executed'].append(sell_result)
        result['total_potential_profit'] += candidate['unrealized_pl']
    
    return result

def format_profit_taking_notification(profit_result: Dict) -> str:
    """Format the profit-taking execution result into a readable message"""
    lines = []
    lines.append("\n💰 Profit Taking Analysis")
    lines.append("=" * 30)
    
    lines.append(f"Positions Evaluated: {profit_result['positions_evaluated']}")
    lines.append(f"Profit Threshold: {profit_result['profit_threshold']}%")
    lines.append("")
    
    if not profit_result['profit_taking_triggered']:
        lines.append(f"❌ No Profit Taking")
        lines.append(f"Reason: {profit_result.get('message', 'No positions above threshold')}")
        return "\n".join(lines)
    
    lines.append(f"✅ Profit Taking Triggered")
    lines.append(f"Positions to Sell: {profit_result['positions_to_sell']}")
    lines.append(f"Total Potential Profit: ${profit_result['total_potential_profit']:,.2f}")
    lines.append("")
    
    for i, sell in enumerate(profit_result['sells_executed'], 1):
        lines.append(f"Position {i}:")
        
        if 'position_details' in sell:
            details = sell['position_details']
            lines.append(f"  Symbol: {details['symbol']}")
            lines.append(f"  Entry: ${details['avg_entry_price']:.2f}")
            lines.append(f"  Current: ${details['current_price']:.2f}")
            lines.append(f"  Profit: ${details['unrealized_pl']:,.2f} ({details['unrealized_plpc']:.2f}%)")
            lines.append(f"  Quantity: {details['qty']} contract(s)")
        
        lines.append("")
        
        if sell['status'] == 'success':
            lines.append(f"  ✅ Sell Order Placed")
            lines.append(f"  Order ID: {sell['order_id']}")
            lines.append(f"  Limit Price: ${sell['limit_price']:.2f}")
            lines.append(f"  Time in Force: {sell['time_in_force']}")
            lines.append(f"  Status: {sell['order_status']}")
        elif sell['status'] == 'error':
            lines.append(f"  ❌ Sell Order Failed")
            lines.append(f"  Error: {sell['error']}")
        
        lines.append("")
    
    return "\n".join(lines)

def format_account_summary(account_info: Dict, positions: list) -> str:
    """Format account information into a readable summary with enhanced position details"""
    lines = []
    lines.append("\n💼 Account Summary")
    lines.append("=" * 30)
    
    if account_info.get('status') == 'error':
        lines.append(f"❌ Error: {account_info['error']}")
        return "\n".join(lines)
    
    lines.append(f"Status: {account_info['status']}")
    lines.append(f"Buying Power: ${account_info['buying_power']:,.2f}")
    lines.append(f"Cash: ${account_info['cash']:,.2f}")
    lines.append(f"Portfolio Value: ${account_info['portfolio_value']:,.2f}")
    
    if account_info.get('trading_blocked'):
        lines.append("⚠️ Trading is currently blocked")
    
    if account_info.get('pattern_day_trader'):
        lines.append("📊 Pattern Day Trader Status: Active")
    
    if positions:
        lines.append("")
        lines.append(f"Open Positions: {len(positions)}")
        
        total_unrealized_pl = sum(pos['unrealized_pl'] for pos in positions)
        lines.append(f"Total Unrealized P/L: ${total_unrealized_pl:,.2f}")
        lines.append("")
        
        # Sort by profit percentage descending
        sorted_positions = sorted(positions, key=lambda x: x['unrealized_plpc'], reverse=True)
        
        for pos in sorted_positions:
            pl_symbol = "📈" if pos['unrealized_pl'] >= 0 else "📉"
            profit_marker = " 🎯" if pos['unrealized_plpc'] >= 7.0 else ""
            stop_marker = " 🛑" if pos['unrealized_plpc'] <= -20.0 else ""
            
            lines.append(f"{pl_symbol} {pos['symbol']}{profit_marker}{stop_marker}")
            lines.append(f"   {pos['qty']} @ ${pos['avg_entry_price']:.2f} → ${pos['current_price']:.2f}")
            lines.append(f"   P/L: ${pos['unrealized_pl']:+,.2f} ({pos['unrealized_plpc']:+.2f}%)")
            
        lines.append("")
        if any(pos['unrealized_plpc'] >= 7.0 for pos in positions):
            lines.append("🎯 = Ready for profit taking (≥7%)")
        if any(pos['unrealized_plpc'] <= -20.0 for pos in positions):
            lines.append("🛑 = Stop loss triggered (≤-20%)")
    else:
        lines.append("")
        lines.append("No open positions")
    
    return "\n".join(lines)

