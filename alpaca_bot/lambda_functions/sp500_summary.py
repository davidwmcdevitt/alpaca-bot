import json
import os
import requests
from datetime import datetime
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockLatestQuoteRequest, StockLatestTradeRequest, StockBarsRequest
from alpaca.data.timeframe import TimeFrame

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

def send_pushover_notification(message, app_token, user_key):
    """Send notification via Pushover API"""
    url = "https://api.pushover.net/1/messages.json"
    data = {
        "token": app_token,
        "user": user_key,
        "message": message,
        "title": "S&P500 Daily Summary"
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
        
        # Initialize Alpaca client
        base_url = alpaca_config.get('base_url', 'https://paper-api.alpaca.markets')
        alpaca_client = StockHistoricalDataClient(
            api_key=api_key,
            api_secret_key=api_secret,
            raw_data=False
        )
        
        # Fetch S&P500 data
        sp500_data = get_sp500_data(alpaca_client, symbol='SPY')
        
        # Format summary message
        summary_message = format_summary_message(sp500_data)
        
        # Send Pushover notification
        result = send_pushover_notification(summary_message, app_token, user_key)
        
        return {
            'statusCode': 200,
            'body': json.dumps({
                'message': 'S&P500 summary sent successfully',
                'pushover_status': result.get('status', 1),
                'data': sp500_data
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

