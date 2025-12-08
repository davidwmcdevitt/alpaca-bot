import json
import os
import requests
from datetime import datetime
from alpaca.data.historical import StockHistoricalDataClient, OptionHistoricalDataClient
from alpaca.data.requests import StockLatestQuoteRequest, StockLatestTradeRequest, StockBarsRequest
from alpaca.data.timeframe import TimeFrame
from alpaca.trading.client import TradingClient
from alpaca.trading.enums import ContractType
from options_analyzer import find_optimal_option_purchase, format_option_recommendation
from auto_trader import (
    execute_auto_trade, 
    format_trade_notification,
    get_account_info,
    get_open_positions,
    format_account_summary,
    execute_profit_taking,
    format_profit_taking_notification,
    execute_stop_losses,
    format_stop_loss_notification
)

def load_config():
    """Load configuration from config.json"""
    # Try multiple possible locations for config.json
    possible_paths = [
        '/var/task/config.json',  # Same directory as Lambda code
        os.path.join(os.path.dirname(__file__), 'config.json'),  # Same directory as this file
        os.path.join(os.path.dirname(__file__), '..', 'config.json'),  # Parent directory
    ]
    
    for config_path in possible_paths:
        try:
            with open(config_path, 'r') as f:
                return json.load(f)
        except FileNotFoundError:
            continue
    
    # Fallback to environment variables if config.json not found
    return {
        'pushover': {
            'app_token': os.environ.get('PUSHOVER_APP_TOKEN'),
            'user_key': os.environ.get('PUSHOVER_USER_KEY')
        },
        'alpaca': {
            'api_key': os.environ.get('ALPACA_API_KEY'),
            'api_secret': os.environ.get('ALPACA_API_SECRET'),
            'base_url': os.environ.get('ALPACA_BASE_URL', 'https://paper-api.alpaca.markets')
        },
        'options': {
            'target_investment': float(os.environ.get('OPTIONS_TARGET_INVESTMENT', '1000')),
            'min_months': int(os.environ.get('OPTIONS_MIN_MONTHS', '6')),
            'max_months': int(os.environ.get('OPTIONS_MAX_MONTHS', '12')),
            'ideal_months': int(os.environ.get('OPTIONS_IDEAL_MONTHS', '9'))
        },
        'trading': {
            'enabled': os.environ.get('AUTO_TRADING_ENABLED', 'true').lower() == 'true',
            'threshold': float(os.environ.get('TRADING_THRESHOLD', '0.6')),
            'order_type': os.environ.get('TRADING_ORDER_TYPE', 'market'),
            'profit_taking_enabled': os.environ.get('PROFIT_TAKING_ENABLED', 'true').lower() == 'true',
            'profit_threshold': float(os.environ.get('PROFIT_THRESHOLD', '7.0')),
            'stop_loss_enabled': os.environ.get('STOP_LOSS_ENABLED', 'true').lower() == 'true',
            'stop_loss_threshold': float(os.environ.get('STOP_LOSS_THRESHOLD', '-20.0'))
        }
    }

def get_sp500_data(alpaca_client, symbol='SPY'):
    """
    Fetch comprehensive S&P500 data from Alpaca API.
    Uses SPY (S&P500 ETF) as proxy for the index.
    """
    data = {}
    
    try:
        # Get latest trade data
        trade_request = StockLatestTradeRequest(symbol_or_symbols=symbol)
        trade_data = alpaca_client.get_stock_latest_trade(trade_request)
        if symbol in trade_data:
            trade = trade_data[symbol]
            data['current_price'] = float(trade.price)
            data['trade_time'] = trade.timestamp.isoformat() if trade.timestamp else None
        
        # Get latest quote data
        quote_request = StockLatestQuoteRequest(symbol_or_symbols=symbol)
        quote_data = alpaca_client.get_stock_latest_quote(quote_request)
        if symbol in quote_data:
            quote = quote_data[symbol]
            data['bid_price'] = float(quote.bid_price) if quote.bid_price else None
            data['ask_price'] = float(quote.ask_price) if quote.ask_price else None
            data['bid_size'] = int(quote.bid_size) if quote.bid_size else None
            data['ask_size'] = int(quote.ask_size) if quote.ask_size else None
            data['quote_time'] = quote.timestamp.isoformat() if quote.timestamp else None
        
        # Get today's bar data (OHLCV)
        today = datetime.now().date()
        bars_request = StockBarsRequest(
            symbol_or_symbols=symbol,
            start=today,
            timeframe=TimeFrame.Day
        )
        bars_data = alpaca_client.get_stock_bars(bars_request)
        if symbol in bars_data and len(bars_data[symbol]) > 0:
            bar = bars_data[symbol][-1]  # Get the most recent bar
            data['open'] = float(bar.open)
            data['high'] = float(bar.high)
            data['low'] = float(bar.low)
            data['close'] = float(bar.close)
            data['volume'] = int(bar.volume)
            data['trade_count'] = int(bar.trade_count) if hasattr(bar, 'trade_count') and bar.trade_count else None
            data['vwap'] = float(bar.vwap) if hasattr(bar, 'vwap') and bar.vwap else None
            data['bar_time'] = bar.timestamp.isoformat() if bar.timestamp else None
        
        # Get previous day's close for comparison
        from datetime import timedelta
        yesterday = today - timedelta(days=1)
        prev_bars_request = StockBarsRequest(
            symbol_or_symbols=symbol,
            start=yesterday,
            end=today,
            timeframe=TimeFrame.Day
        )
        prev_bars_data = alpaca_client.get_stock_bars(prev_bars_request)
        if symbol in prev_bars_data and len(prev_bars_data[symbol]) > 0:
            prev_bar = prev_bars_data[symbol][-1]
            data['previous_close'] = float(prev_bar.close)
            if 'current_price' in data:
                data['change'] = data['current_price'] - data['previous_close']
                data['change_percent'] = (data['change'] / data['previous_close']) * 100 if data['previous_close'] != 0 else 0
        
    except Exception as e:
        print(f"Error fetching data from Alpaca: {str(e)}")
        raise
    
    return data

def format_summary_message(data):
    """Format the S&P500 data into a readable summary message"""
    lines = []
    lines.append("📊 S&P500 Daily Summary")
    lines.append("=" * 30)
    
    if 'current_price' in data:
        lines.append(f"Current Price: ${data['current_price']:.2f}")
    
    if 'previous_close' in data:
        lines.append(f"Previous Close: ${data['previous_close']:.2f}")
    
    if 'change' in data and 'change_percent' in data:
        change_sign = "+" if data['change'] >= 0 else ""
        percent_sign = "+" if data['change_percent'] >= 0 else ""
        lines.append(f"Change: {change_sign}${data['change']:.2f} ({percent_sign}{data['change_percent']:.2f}%)")
    
    if 'open' in data:
        lines.append(f"Open: ${data['open']:.2f}")
    
    if 'high' in data:
        lines.append(f"High: ${data['high']:.2f}")
    
    if 'low' in data:
        lines.append(f"Low: ${data['low']:.2f}")
    
    if 'close' in data:
        lines.append(f"Close: ${data['close']:.2f}")
    
    if 'volume' in data:
        lines.append(f"Volume: {data['volume']:,}")
    
    if 'vwap' in data and data['vwap']:
        lines.append(f"VWAP: ${data['vwap']:.2f}")
    
    if 'bid_price' in data and data['bid_price']:
        lines.append(f"Bid: ${data['bid_price']:.2f} (Size: {data.get('bid_size', 'N/A')})")
    
    if 'ask_price' in data and data['ask_price']:
        lines.append(f"Ask: ${data['ask_price']:.2f} (Size: {data.get('ask_size', 'N/A')})")
    
    if 'trade_count' in data and data['trade_count']:
        lines.append(f"Trade Count: {data['trade_count']:,}")
    
    if 'trade_time' in data and data['trade_time']:
        lines.append(f"Last Trade: {data['trade_time']}")
    
    lines.append("")
    lines.append(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S %Z')}")
    
    return "\n".join(lines)

def send_pushover_notification(message, app_token, user_key, priority=0):
    """
    Send notification via Pushover API
    
    Args:
        message: The notification message
        app_token: Pushover app token
        user_key: Pushover user key
        priority: Priority level (-2 to 2, default 0)
    """
    url = "https://api.pushover.net/1/messages.json"
    data = {
        "token": app_token,
        "user": user_key,
        "message": message,
        "title": "S&P500 Daily Summary & Trading",
        "priority": priority
    }
    
    response = requests.post(url, data=data)
    response.raise_for_status()
    return response.json()

def lambda_handler(event, context):
    """Lambda handler function"""
    try:
        # Load configuration
        config = load_config()
        
        # Validate Pushover credentials
        pushover_config = config.get('pushover', {})
        app_token = pushover_config.get('app_token')
        user_key = pushover_config.get('user_key')
        
        if not app_token or not user_key:
            raise ValueError("Pushover credentials not found in config.json or environment variables")
        
        # Validate Alpaca credentials
        alpaca_config = config.get('alpaca', {})
        api_key = alpaca_config.get('api_key')
        api_secret = alpaca_config.get('api_secret')
        
        if not api_key or not api_secret:
            raise ValueError("Alpaca API credentials not found in config.json or environment variables")
        
        # Initialize Alpaca clients
        base_url = alpaca_config.get('base_url', 'https://paper-api.alpaca.markets')
        alpaca_client = StockHistoricalDataClient(
            api_key=api_key,
            api_secret_key=api_secret,
            raw_data=False
        )
        
        # Options data client
        options_client = OptionHistoricalDataClient(
            api_key=api_key,
            api_secret_key=api_secret
        )
        
        # Trading client for account info and options contracts
        trading_client = TradingClient(
            api_key=api_key,
            secret_key=api_secret,
            paper=True  # Paper trading
        )
        
        # Fetch S&P500 data
        sp500_data = get_sp500_data(alpaca_client, symbol='SPY')
        
        # Format summary message
        summary_message = format_summary_message(sp500_data)
        
        # Get options configuration
        options_config = config.get('options', {})
        target_investment = options_config.get('target_investment', 1000.0)
        min_months = options_config.get('min_months', 6)
        max_months = options_config.get('max_months', 12)
        ideal_months = options_config.get('ideal_months', 9)
        
        # Find optimal option purchases for both CALL and PUT
        current_price = sp500_data.get('current_price')
        
        call_recommendation = find_optimal_option_purchase(
            trading_client=trading_client,
            option_data_client=options_client,
            symbol='SPY',
            target_investment=target_investment,
            min_months=min_months,
            max_months=max_months,
            ideal_months=ideal_months,
            option_type=ContractType.CALL,
            stock_client=alpaca_client,
            current_price=current_price
        )
        
        put_recommendation = find_optimal_option_purchase(
            trading_client=trading_client,
            option_data_client=options_client,
            symbol='SPY',
            target_investment=target_investment,
            min_months=min_months,
            max_months=max_months,
            ideal_months=ideal_months,
            option_type=ContractType.PUT,
            stock_client=alpaca_client,
            current_price=current_price
        )
        
        # Get account information and positions
        account_info = get_account_info(trading_client)
        positions = get_open_positions(trading_client)
        
        # Get trading configuration
        trading_config = config.get('trading', {})
        stop_loss_enabled = trading_config.get('stop_loss_enabled', True)
        stop_loss_threshold = trading_config.get('stop_loss_threshold', -20.0)
        profit_taking_enabled = trading_config.get('profit_taking_enabled', True)
        profit_threshold = trading_config.get('profit_threshold', 7.0)
        auto_trading_enabled = trading_config.get('enabled', True)
        trading_threshold = trading_config.get('threshold', 0.6)
        order_type = trading_config.get('order_type', 'market')
        
        # Stop-loss logic (execute FIRST - cut losses immediately)
        stop_result = None
        stop_summary = ""
        
        if stop_loss_enabled and positions:
            stop_result = execute_stop_losses(
                trading_client=trading_client,
                positions=positions,
                stop_loss_threshold=stop_loss_threshold
            )
            stop_summary = format_stop_loss_notification(stop_result)
        elif stop_loss_enabled and not positions:
            stop_summary = "\n🛑 Stop Loss: No positions to evaluate"
        else:
            stop_summary = "\n🛑 Stop Loss: Disabled"
        
        # Profit-taking logic (execute SECOND - after stops)
        profit_result = None
        profit_summary = ""
        
        # Refresh positions after stop losses
        if stop_result and stop_result.get('stop_loss_triggered'):
            positions = get_open_positions(trading_client)
        
        if profit_taking_enabled and positions:
            profit_result = execute_profit_taking(
                trading_client=trading_client,
                positions=positions,
                profit_threshold=profit_threshold
            )
            profit_summary = format_profit_taking_notification(profit_result)
        elif profit_taking_enabled and not positions:
            profit_summary = "\n💰 Profit Taking: No positions to evaluate"
        else:
            profit_summary = "\n💰 Profit Taking: Disabled"
        
        # Format account summary (will show updated info after exits)
        account_summary = format_account_summary(account_info, positions)
        
        # Format options recommendations
        call_summary = format_option_recommendation(call_recommendation)
        put_summary = format_option_recommendation(put_recommendation)
        options_summary = call_summary + "\n" + put_summary
        
        # Auto-trading logic (execute THIRD - after managing existing positions)
        trade_result = None
        trade_summary = ""
        
        if auto_trading_enabled:
            # Only execute if we have a valid market change percentage
            if 'change_percent' in sp500_data:
                trade_result = execute_auto_trade(
                    trading_client=trading_client,
                    market_change_percent=sp500_data['change_percent'],
                    call_option=call_recommendation,
                    put_option=put_recommendation,
                    threshold=trading_threshold,
                    order_type=order_type,
                    use_limit_price=True
                )
                trade_summary = format_trade_notification(trade_result)
            else:
                trade_summary = "\n🤖 Automated Trading: Skipped (no market change data)"
        else:
            trade_summary = "\n🤖 Automated Trading: Disabled"
        
        # Combine all summaries
        full_message = summary_message + options_summary + account_summary + stop_summary + profit_summary + trade_summary
        
        # Send Pushover notification with higher priority if any action taken
        priority = 1 if (
            (trade_result and trade_result.get('trade_triggered')) or 
            (profit_result and profit_result.get('profit_taking_triggered')) or
            (stop_result and stop_result.get('stop_loss_triggered'))
        ) else 0
        result = send_pushover_notification(full_message, app_token, user_key, priority=priority)
        
        return {
            'statusCode': 200,
            'body': json.dumps({
                'message': 'S&P500 summary with options recommendations sent successfully',
                'pushover_status': result.get('status', 1),
                'stock_data': sp500_data,
                'call_recommendation': call_recommendation,
                'put_recommendation': put_recommendation,
                'account_info': account_info,
                'positions_count': len(positions),
                'stop_result': stop_result,
                'profit_result': profit_result,
                'trade_result': trade_result,
                'auto_trading_enabled': auto_trading_enabled,
                'stop_loss_enabled': stop_loss_enabled,
                'profit_taking_enabled': profit_taking_enabled
            })
        }
    
    except Exception as e:
        print(f"Error in lambda_handler: {str(e)}")
        return {
            'statusCode': 500,
            'body': json.dumps({
                'error': str(e)
            })
        }

