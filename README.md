# TradingView to TopstepX Automation

A complete automation solution to connect TradingView strategy alerts to TopstepX (ProjectX) API for automated trading.

## Architecture

```
+-------------------+      +-------------+      +-------------------+      +-------------+
|   TradingView     | ---> |    ngrok    | ---> |  Python Script    | ---> | TopstepX    |
|   Alert           |      |   Tunnel    |      |  (Webhook         |      | (ProjectX   |
|                   |      |             |      |   Server)         |      |  API)       |
+-------------------+      +-------------+      +-------------------+      +-------------+

   Sends JSON           Routes through      Receives alert,        Executes the
   webhook to           internet to your    processes it,          actual trade
   your URL             local computer      calls API              on your account
```

## Features

### GUI Dashboard
- **Control Panel**: Start/Stop server, ngrok integration, connection status
- **Settings**: Edit all configuration variables live
- **Position Management**: View/modify/close trades
- **Orders Tab**: View and cancel open orders
- **Signal Log**: See all signals with rejection reasons

### Risk Management
- Daily loss limit protection
- Maximum stop loss rules
- Time-based position sizing (night/day contracts)
- Pyramiding support

### Automation
- Automatic webhook processing
- Stop loss updates (break-even, trailing)
- Position pyramiding
- Symbol mapping (TradingView to TopstepX)

## Installation

### Prerequisites

1. **Python 3.8+** installed
2. **ngrok** installed (for receiving webhooks from TradingView)
   ```bash
   # macOS
   brew install ngrok

   # Windows (with chocolatey)
   choco install ngrok

   # Linux
   snap install ngrok
   ```

3. **TopstepX Account** with API access

### Setup

1. **Clone or download the repository**

2. **Install Python dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure the application**

   Edit `config.json` with your settings:
   ```json
   {
     "api_key": "YOUR_API_KEY_HERE",
     "account_id": "YOUR_ACCOUNT_ID_HERE",
     "webhook_secret": "YOUR_SECRET_KEY"
   }
   ```

4. **Set up ngrok (optional but recommended)**
   ```bash
   ngrok config add-authtoken YOUR_NGROK_AUTH_TOKEN
   ```

## Usage

### Starting the Application

```bash
python topstepx_automation.py
```

This will open the GUI dashboard.

### Setting Up TradingView

1. **Add the Pine Script to TradingView**
   - Open TradingView
   - Go to Pine Editor
   - Copy the contents of `Breakout_Strategy_Webhook.pine`
   - Save and add to chart

2. **Configure the strategy settings**
   - Set your Webhook Secret Key (must match `config.json`)
   - Adjust other strategy parameters as needed

3. **Create an Alert**
   - Right-click on chart > Add Alert
   - Condition: Select the strategy
   - Alert name: Give it a descriptive name
   - **Webhook URL**: Use the ngrok URL shown in the GUI (e.g., `https://abc123.ngrok-free.app/webhook`)
   - Enable webhooks

### GUI Overview

#### Control Tab
- **Start Server**: Starts the webhook server and ngrok tunnel
- **Stop Server**: Stops all services
- **ngrok URL**: Copy this URL for TradingView webhook
- **Current Position**: Shows your active position
- **Manual Controls**: Place manual orders or flatten all

#### Settings Tab
- **API Settings**: TopstepX API credentials
- **Webhook Settings**: Port and secret key
- **ngrok Settings**: Auth token
- **Position Sizing**: Night/Day contracts
- **Risk Management**: Daily loss limit, max SL

#### Positions Tab
- View all open positions
- Refresh from API

#### Orders Tab
- View all open orders
- Cancel individual or all orders

#### Logs Tab
- **Signal Log**: All received signals with status and rejection reasons
- **Application Log**: Detailed application logs

## Webhook Payload Format

The Pine Script sends JSON payloads in this format:

### Entry Signal
```json
{
  "action": "buy",
  "side": "long",
  "symbol": "MNQ1!",
  "quantity": 5,
  "entry_price": 21850.50,
  "stop_loss": 21800.00,
  "take_profit": 21950.00,
  "risk": 50.5,
  "secret": "YOUR_SECRET_KEY",
  "timestamp": 1700000000000
}
```

### Exit Signal
```json
{
  "action": "exit",
  "side": "long",
  "symbol": "MNQ1!",
  "exit_price": 21900.00,
  "reason": "TP HIT",
  "secret": "YOUR_SECRET_KEY",
  "timestamp": 1700000000000
}
```

### Stop Loss Update
```json
{
  "action": "update_sl",
  "side": "long",
  "symbol": "MNQ1!",
  "stop_loss": 21850.00,
  "reason": "break_even",
  "secret": "YOUR_SECRET_KEY",
  "timestamp": 1700000000000
}
```

### Pyramid Add
```json
{
  "action": "add",
  "side": "long",
  "symbol": "MNQ1!",
  "quantity": 1,
  "stop_loss": 21870.00,
  "pyramid_level": 2,
  "secret": "YOUR_SECRET_KEY",
  "timestamp": 1700000000000
}
```

## Configuration Options

| Option | Description | Default |
|--------|-------------|---------|
| `api_url` | TopstepX API base URL | `https://api.topstepx.com` |
| `api_key` | Your API key | - |
| `account_id` | Your account ID | - |
| `webhook_port` | Local port for webhook server | `8000` |
| `webhook_secret` | Secret key for authentication | - |
| `night_contracts` | Position size during night (16:00-07:00) | `5` |
| `day_contracts` | Position size during day (07:00-16:00) | `2` |
| `daily_loss_limit` | Maximum daily loss in dollars | `1000` |
| `max_sl_points` | Maximum stop loss distance | `100` |
| `reduced_sl_points` | Reduced SL when max exceeded | `50` |
| `use_ngrok` | Enable ngrok tunneling | `true` |
| `symbol_map` | TradingView to TopstepX symbol mapping | See config |

## Symbol Mapping

The application maps TradingView symbols to TopstepX symbols:

| TradingView | TopstepX |
|-------------|----------|
| `MNQ1!` | `MNQZ4` |
| `MES1!` | `MESZ4` |
| `MNQZ2024` | `MNQZ4` |
| `MESZ2024` | `MESZ4` |

Add custom mappings in `config.json`.

## Signal Rejection Reasons

The application may reject signals for various reasons:

| Reason | Description |
|--------|-------------|
| Daily loss limit reached | P&L exceeds configured limit |
| Already in long position | Duplicate long signal |
| Already in short position | Duplicate short signal |
| API error | Failed to communicate with TopstepX |

All rejections are logged with their reasons in the Signal Log tab.

## Troubleshooting

### ngrok not found
Install ngrok from https://ngrok.com/download

### Webhook not receiving alerts
1. Check ngrok is running (URL should be displayed)
2. Verify webhook URL in TradingView alert settings
3. Check secret key matches in Pine Script and config

### API connection failed
1. Verify API key and account ID
2. Check TopstepX API status
3. Ensure account has API access enabled

### Signals being rejected
Check the Signal Log tab for rejection reasons and adjust settings accordingly.

## Security Notes

- Keep your `api_key` and `webhook_secret` secure
- Don't share your ngrok URLs publicly
- Use a strong, unique secret key
- Consider using environment variables for sensitive data

## File Structure

```
/
|-- topstepx_automation.py      # Main application with GUI
|-- Breakout_Strategy_Webhook.pine  # Updated Pine Script with webhooks
|-- config.json                 # Configuration file
|-- requirements.txt            # Python dependencies
|-- README.md                   # This documentation
|-- Breakout_Strategy_Documentation.md  # Original strategy docs
|-- Breakout_Strategy_with_Trailing_SL_v2 (1).txt  # Original strategy
```

## License

This work is licensed under Attribution-NonCommercial-ShareAlike 4.0 International (CC BY-NC-SA 4.0)

Original strategy by LuxAlgo - Modified for automation.

## Support

For issues or questions:
1. Check the Troubleshooting section
2. Review the signal logs for rejection reasons
3. Verify all configuration settings

## Version History

- **v1.0.0** - Initial release with full GUI dashboard
  - Webhook server with ngrok integration
  - Complete TopstepX API integration
  - Signal logging with rejection reasons
  - Manual trading controls
  - Risk management features
