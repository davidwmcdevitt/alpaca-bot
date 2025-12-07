
# Welcome to your CDK Python project!

This is a blank project for CDK development with Python.

The `cdk.json` file tells the CDK Toolkit how to execute your app.

This project is set up like a standard Python project.  The initialization
process also creates a virtualenv within this project, stored under the `.venv`
directory.  To create the virtualenv it assumes that there is a `python3`
(or `python` for Windows) executable in your path with access to the `venv`
package. If for any reason the automatic creation of the virtualenv fails,
you can create the virtualenv manually.

To manually create a virtualenv on MacOS and Linux:

```
$ python3 -m venv .venv
```

After the init process completes and the virtualenv is created, you can use the following
step to activate your virtualenv.

```
$ source .venv/bin/activate
```

If you are a Windows platform, you would activate the virtualenv like this:

```
% .venv\Scripts\activate.bat
```

Once the virtualenv is activated, you can install the required dependencies.

```
$ pip install -r requirements.txt
```

At this point you can now synthesize the CloudFormation template for this code.

```
$ cdk synth
```

To add additional dependencies, for example other CDK libraries, just add
them to your `setup.py` file and rerun the `pip install -r requirements.txt`
command.

## Useful commands

 * `cdk ls`          list all stacks in the app
 * `cdk synth`       emits the synthesized CloudFormation template
 * `cdk deploy`      deploy this stack to your default AWS account/region
 * `cdk diff`        compare deployed stack with current state
 * `cdk docs`        open CDK documentation

## Reference Resources

### Pushover API

Pushover is used for sending push notifications from the trading bot. The Pushover API allows you to send messages to mobile devices and desktops.

- **Documentation**: https://pushover.net/api
- **Required Environment Variables**:
  - `PUSHOVER_APP_TOKEN`: Your Pushover application token
  - `PUSHOVER_USER_KEY`: Your Pushover user key

To get started with Pushover:
1. Create an account at https://pushover.net
2. Create an application to get your app token
3. Get your user key from your account dashboard

### Alpaca API

Alpaca provides API-first trading solutions for stocks and crypto. This bot manages both paper trading and real trading accounts.

- **Documentation**: https://docs.alpaca.markets/docs/getting-started
- **Trading API**: Used for placing orders, managing positions, and accessing account information
- **Paper Trading**: A simulated trading environment for testing strategies without real money
- **Real Trading**: Live trading with actual funds

**Account Types**:
- **Paper Trading Account**: Use for testing and development. Provides a simulated trading environment with virtual funds.
- **Real Trading Account**: Use for live trading with actual capital. Requires proper credentials and careful risk management.

**Required Alpaca Credentials**:
- API Key ID
- API Secret Key
- Base URL (different for paper vs live trading)
  - Paper Trading: `https://paper-api.alpaca.markets`
  - Live Trading: `https://api.alpaca.markets`

For detailed API documentation, authentication methods, and trading examples, refer to the [Alpaca API Documentation](https://docs.alpaca.markets/docs/getting-started).

Enjoy!
