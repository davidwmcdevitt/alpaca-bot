from aws_cdk import (
    Duration,
    Stack,
    aws_lambda as lambda_,
    aws_events as events,
    aws_events_targets as targets,
)
from constructs import Construct

class AlpacaBotStack(Stack):

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Lambda function for S&P500 daily summary
        # 
        # Configuration: The Lambda function will look for config.json in the following locations:
        # 1. /var/task/config.json (same directory as Lambda code)
        # 2. Same directory as the handler file
        # 3. Parent directory
        # 4. Environment variables (PUSHOVER_APP_TOKEN, PUSHOVER_USER_KEY, ALPACA_API_KEY, etc.)
        #
        # To include config.json in the Lambda package, copy it to alpaca_bot/lambda_functions/
        # before running 'cdk deploy', or use environment variables instead.
        sp500_lambda = lambda_.Function(
            self, "SP500SummaryFunction",
            runtime=lambda_.Runtime.PYTHON_3_12,
            handler="sp500_summary.lambda_handler",
            code=lambda_.Code.from_asset("alpaca_bot/lambda_functions"),
            timeout=Duration.seconds(30),
            memory_size=256,
            environment={
                # Allow fallback to environment variables if config.json not found
                "PYTHONPATH": "/var/task"
            }
        )

        # EventBridge rule for daily execution at 12pm CST (6pm UTC) on weekdays
        # Note: CST is UTC-6, so 12pm CST = 6pm UTC
        # This handles standard time; adjust if DST handling is needed
        daily_rule = events.Rule(
            self, "SP500DailySchedule",
            schedule=events.Schedule.cron(
                minute="0",
                hour="18",  # 6pm UTC = 12pm CST
                week_day="MON-FRI",
                month="*",
                year="*"
            ),
            description="Daily S&P500 summary at 12pm CST on weekdays"
        )

        # Add Lambda as target for the EventBridge rule
        daily_rule.add_target(targets.LambdaFunction(sp500_lambda))
