import os
from aws_cdk import (
    Duration,
    Stack,
    aws_lambda as lambda_,
    aws_events as events,
    aws_events_targets as targets,
)
import aws_cdk.aws_lambda_python_alpha as lambda_python
from constructs import Construct

class AlpacaBotStack(Stack):

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Lambda function for S&P500 daily summary
        # 
        # Configuration: Uses environment variables for credentials:
        # - PUSHOVER_APP_TOKEN: Pushover application token
        # - PUSHOVER_USER_KEY: Pushover user key
        # - ALPACA_API_KEY: Alpaca API key
        # - ALPACA_API_SECRET: Alpaca API secret key
        # - ALPACA_BASE_URL: Alpaca API base URL (optional, defaults to paper trading)
        #
        # Note: PythonFunction requires Docker to be running during 'cdk deploy'
        # to bundle dependencies from lambda_functions/requirements.txt
        # Install aws-cdk.aws-lambda-python-alpha package: pip install aws-cdk.aws-lambda-python-alpha
        sp500_lambda = lambda_python.PythonFunction(
            self, "SP500SummaryFunction",
            entry="alpaca_bot/lambda_functions",
            runtime=lambda_.Runtime.PYTHON_3_12,
            index="sp500_summary.py",
            handler="lambda_handler",
            timeout=Duration.seconds(60),
            memory_size=512,
            environment={
                # Environment variables for configuration
                # Values can be provided via:
                # 1. CDK context: cdk deploy --context pushover_app_token=xxx
                # 2. Environment variables: export PUSHOVER_APP_TOKEN=xxx
                # 3. cdk.json context section
                "PUSHOVER_APP_TOKEN": (
                    self.node.try_get_context("pushover_app_token") or 
                    os.environ.get("PUSHOVER_APP_TOKEN", "")
                ),
                "PUSHOVER_USER_KEY": (
                    self.node.try_get_context("pushover_user_key") or 
                    os.environ.get("PUSHOVER_USER_KEY", "")
                ),
                "ALPACA_API_KEY": (
                    self.node.try_get_context("alpaca_api_key") or 
                    os.environ.get("ALPACA_API_KEY", "")
                ),
                "ALPACA_API_SECRET": (
                    self.node.try_get_context("alpaca_api_secret") or 
                    os.environ.get("ALPACA_API_SECRET", "")
                ),
                "ALPACA_BASE_URL": (
                    self.node.try_get_context("alpaca_base_url") or 
                    os.environ.get("ALPACA_BASE_URL", "https://paper-api.alpaca.markets")
                ),
                "OPTIONS_TARGET_INVESTMENT": (
                    self.node.try_get_context("options_target_investment") or 
                    os.environ.get("OPTIONS_TARGET_INVESTMENT", "1000")
                ),
                "OPTIONS_MIN_MONTHS": (
                    self.node.try_get_context("options_min_months") or 
                    os.environ.get("OPTIONS_MIN_MONTHS", "6")
                ),
                "OPTIONS_MAX_MONTHS": (
                    self.node.try_get_context("options_max_months") or 
                    os.environ.get("OPTIONS_MAX_MONTHS", "12")
                ),
                "OPTIONS_IDEAL_MONTHS": (
                    self.node.try_get_context("options_ideal_months") or 
                    os.environ.get("OPTIONS_IDEAL_MONTHS", "9")
                ),
                "AUTO_TRADING_ENABLED": (
                    self.node.try_get_context("auto_trading_enabled") or 
                    os.environ.get("AUTO_TRADING_ENABLED", "true")
                ),
                "TRADING_THRESHOLD": (
                    self.node.try_get_context("trading_threshold") or 
                    os.environ.get("TRADING_THRESHOLD", "0.6")
                ),
                "TRADING_ORDER_TYPE": (
                    self.node.try_get_context("trading_order_type") or 
                    os.environ.get("TRADING_ORDER_TYPE", "market")
                ),
                "PROFIT_TAKING_ENABLED": (
                    self.node.try_get_context("profit_taking_enabled") or 
                    os.environ.get("PROFIT_TAKING_ENABLED", "true")
                ),
                "PROFIT_THRESHOLD": (
                    self.node.try_get_context("profit_threshold") or 
                    os.environ.get("PROFIT_THRESHOLD", "7.0")
                ),
                "STOP_LOSS_ENABLED": (
                    self.node.try_get_context("stop_loss_enabled") or 
                    os.environ.get("STOP_LOSS_ENABLED", "true")
                ),
                "STOP_LOSS_THRESHOLD": (
                    self.node.try_get_context("stop_loss_threshold") or 
                    os.environ.get("STOP_LOSS_THRESHOLD", "-20.0")
                ),
                "PYTHONPATH": "/var/task"
            }
        )

        # EventBridge rules for daily execution at 12pm Central Time on weekdays
        # Handles DST properly with two separate rules:
        # - CDT (Mar-Oct): 12pm CDT = 5pm UTC (hour="17")
        # - CST (Nov-Feb): 12pm CST = 6pm UTC (hour="18")
        
        # Rule for CDT months (March through October)
        # CDT is UTC-5, so 12pm CDT = 5pm UTC
        cdt_rule = events.Rule(
            self, "SP500DailyScheduleCDT",
            schedule=events.Schedule.cron(
                minute="0",
                hour="17",  # 5pm UTC = 12pm CDT
                week_day="MON-FRI",
                month="3-10",  # March through October
                year="*"
            ),
            description="Daily S&P500 summary at 12pm CDT (5pm UTC) on weekdays during daylight saving time"
        )
        cdt_rule.add_target(targets.LambdaFunction(sp500_lambda))

        # Rule for CST months (November through February)
        # CST is UTC-6, so 12pm CST = 6pm UTC
        cst_rule = events.Rule(
            self, "SP500DailyScheduleCST",
            schedule=events.Schedule.cron(
                minute="0",
                hour="18",  # 6pm UTC = 12pm CST
                week_day="MON-FRI",
                month="11-12,1-2",  # November, December, January, February
                year="*"
            ),
            description="Daily S&P500 summary at 12pm CST (6pm UTC) on weekdays during standard time"
        )
        cst_rule.add_target(targets.LambdaFunction(sp500_lambda))
