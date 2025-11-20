#!/usr/bin/env python3
"""
TradingView to TopstepX Automation
===================================
A complete GUI application to connect TradingView webhook alerts to TopstepX (ProjectX) API.

Author: TradingView Automation System
Version: 1.0.0
"""

import json
import logging
import threading
import queue
import time
import os
import sys
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import requests
from dataclasses import dataclass, asdict
import uvicorn
from fastapi import FastAPI, Request, HTTPException
from pydantic import BaseModel
import asyncio
import subprocess

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# =============================================================================
# DATA MODELS
# =============================================================================

@dataclass
class Config:
    """Application configuration"""
    # API Settings
    api_url: str = "https://api.topstepx.com"
    api_key: str = ""
    account_id: str = ""

    # Webhook Settings
    webhook_port: int = 8000
    webhook_secret: str = "YOUR_SECRET_KEY"

    # Position Sizing
    night_contracts: int = 5
    day_contracts: int = 2
    day_start_hour: int = 7
    day_end_hour: int = 16

    # Risk Management
    daily_loss_limit: float = 1000.0
    max_sl_points: float = 100.0
    reduced_sl_points: float = 50.0

    # Symbol Mapping (TradingView symbol -> TopstepX symbol)
    symbol_map: Dict[str, str] = None

    # ngrok Settings
    use_ngrok: bool = True
    ngrok_auth_token: str = ""

    def __post_init__(self):
        if self.symbol_map is None:
            self.symbol_map = {
                "MNQZ2024": "MNQZ4",
                "MESZ2024": "MESZ4",
                "MNQ1!": "MNQZ4",
                "MES1!": "MESZ4",
            }


class WebhookPayload(BaseModel):
    """TradingView webhook payload model"""
    action: str
    side: str
    symbol: str
    quantity: Optional[int] = None
    entry_price: Optional[float] = None
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    risk: Optional[float] = None
    exit_price: Optional[float] = None
    reason: Optional[str] = None
    pyramid_level: Optional[int] = None
    secret: str
    timestamp: int


@dataclass
class Position:
    """Current position information"""
    symbol: str
    side: str  # "long" or "short"
    quantity: int
    entry_price: float
    stop_loss: float
    take_profit: float
    timestamp: datetime
    pyramid_level: int = 0
    unrealized_pnl: float = 0.0


@dataclass
class Trade:
    """Trade history record"""
    timestamp: datetime
    action: str
    side: str
    symbol: str
    quantity: int
    price: float
    reason: Optional[str] = None
    pnl: Optional[float] = None


# =============================================================================
# TOPSTEPX API CLIENT
# =============================================================================

class TopstepXClient:
    """Client for TopstepX (ProjectX) API"""

    def __init__(self, config: Config):
        self.config = config
        self.session = requests.Session()
        self.session.headers.update({
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {config.api_key}'
        })
        self.connected = False

    def connect(self) -> bool:
        """Test connection to TopstepX API"""
        try:
            response = self.session.get(f"{self.config.api_url}/api/v1/accounts")
            if response.status_code == 200:
                self.connected = True
                logger.info("Connected to TopstepX API")
                return True
            else:
                logger.error(f"Failed to connect: {response.status_code} - {response.text}")
                return False
        except Exception as e:
            logger.error(f"Connection error: {e}")
            return False

    def get_account_info(self) -> Optional[Dict]:
        """Get account information"""
        try:
            response = self.session.get(
                f"{self.config.api_url}/api/v1/accounts/{self.config.account_id}"
            )
            if response.status_code == 200:
                return response.json()
            return None
        except Exception as e:
            logger.error(f"Error getting account info: {e}")
            return None

    def get_positions(self) -> List[Dict]:
        """Get current positions"""
        try:
            response = self.session.get(
                f"{self.config.api_url}/api/v1/accounts/{self.config.account_id}/positions"
            )
            if response.status_code == 200:
                return response.json()
            return []
        except Exception as e:
            logger.error(f"Error getting positions: {e}")
            return []

    def get_orders(self) -> List[Dict]:
        """Get open orders"""
        try:
            response = self.session.get(
                f"{self.config.api_url}/api/v1/accounts/{self.config.account_id}/orders"
            )
            if response.status_code == 200:
                return response.json()
            return []
        except Exception as e:
            logger.error(f"Error getting orders: {e}")
            return []

    def place_order(self, symbol: str, side: str, quantity: int,
                    order_type: str = "Market", price: float = None,
                    stop_loss: float = None, take_profit: float = None) -> Optional[Dict]:
        """Place an order"""
        try:
            # Map TradingView symbol to TopstepX symbol
            mapped_symbol = self.config.symbol_map.get(symbol, symbol)

            order_data = {
                "accountId": self.config.account_id,
                "symbol": mapped_symbol,
                "side": "Buy" if side.lower() == "long" else "Sell",
                "quantity": quantity,
                "orderType": order_type,
            }

            if price and order_type != "Market":
                order_data["price"] = price

            response = self.session.post(
                f"{self.config.api_url}/api/v1/orders",
                json=order_data
            )

            if response.status_code in [200, 201]:
                result = response.json()
                logger.info(f"Order placed: {side} {quantity} {mapped_symbol}")

                # Place bracket orders for SL/TP if provided
                if stop_loss:
                    self._place_stop_loss(mapped_symbol, side, quantity, stop_loss)
                if take_profit:
                    self._place_take_profit(mapped_symbol, side, quantity, take_profit)

                return result
            else:
                logger.error(f"Order failed: {response.status_code} - {response.text}")
                return None

        except Exception as e:
            logger.error(f"Error placing order: {e}")
            return None

    def _place_stop_loss(self, symbol: str, side: str, quantity: int, price: float):
        """Place stop loss order"""
        try:
            sl_side = "Sell" if side.lower() == "long" else "Buy"
            order_data = {
                "accountId": self.config.account_id,
                "symbol": symbol,
                "side": sl_side,
                "quantity": quantity,
                "orderType": "Stop",
                "stopPrice": price,
            }

            response = self.session.post(
                f"{self.config.api_url}/api/v1/orders",
                json=order_data
            )

            if response.status_code in [200, 201]:
                logger.info(f"Stop loss placed at {price}")
            else:
                logger.error(f"Stop loss failed: {response.text}")

        except Exception as e:
            logger.error(f"Error placing stop loss: {e}")

    def _place_take_profit(self, symbol: str, side: str, quantity: int, price: float):
        """Place take profit order"""
        try:
            tp_side = "Sell" if side.lower() == "long" else "Buy"
            order_data = {
                "accountId": self.config.account_id,
                "symbol": symbol,
                "side": tp_side,
                "quantity": quantity,
                "orderType": "Limit",
                "price": price,
            }

            response = self.session.post(
                f"{self.config.api_url}/api/v1/orders",
                json=order_data
            )

            if response.status_code in [200, 201]:
                logger.info(f"Take profit placed at {price}")
            else:
                logger.error(f"Take profit failed: {response.text}")

        except Exception as e:
            logger.error(f"Error placing take profit: {e}")

    def close_position(self, symbol: str) -> bool:
        """Close all positions for a symbol"""
        try:
            mapped_symbol = self.config.symbol_map.get(symbol, symbol)

            response = self.session.delete(
                f"{self.config.api_url}/api/v1/accounts/{self.config.account_id}/positions/{mapped_symbol}"
            )

            if response.status_code in [200, 204]:
                logger.info(f"Position closed: {mapped_symbol}")
                return True
            else:
                logger.error(f"Close position failed: {response.text}")
                return False

        except Exception as e:
            logger.error(f"Error closing position: {e}")
            return False

    def cancel_all_orders(self, symbol: str = None) -> bool:
        """Cancel all orders or orders for a specific symbol"""
        try:
            if symbol:
                mapped_symbol = self.config.symbol_map.get(symbol, symbol)
                url = f"{self.config.api_url}/api/v1/accounts/{self.config.account_id}/orders?symbol={mapped_symbol}"
            else:
                url = f"{self.config.api_url}/api/v1/accounts/{self.config.account_id}/orders"

            response = self.session.delete(url)

            if response.status_code in [200, 204]:
                logger.info("Orders cancelled")
                return True
            else:
                logger.error(f"Cancel orders failed: {response.text}")
                return False

        except Exception as e:
            logger.error(f"Error cancelling orders: {e}")
            return False

    def flatten_all(self) -> bool:
        """Flatten all positions and cancel all orders"""
        try:
            # Cancel all orders first
            self.cancel_all_orders()

            # Close all positions
            response = self.session.delete(
                f"{self.config.api_url}/api/v1/accounts/{self.config.account_id}/positions"
            )

            if response.status_code in [200, 204]:
                logger.info("All positions flattened")
                return True
            else:
                logger.error(f"Flatten failed: {response.text}")
                return False

        except Exception as e:
            logger.error(f"Error flattening: {e}")
            return False

    def modify_stop_loss(self, order_id: str, new_price: float) -> bool:
        """Modify stop loss price"""
        try:
            order_data = {
                "stopPrice": new_price
            }

            response = self.session.put(
                f"{self.config.api_url}/api/v1/orders/{order_id}",
                json=order_data
            )

            if response.status_code == 200:
                logger.info(f"Stop loss modified to {new_price}")
                return True
            else:
                logger.error(f"Modify SL failed: {response.text}")
                return False

        except Exception as e:
            logger.error(f"Error modifying SL: {e}")
            return False


# =============================================================================
# WEBHOOK SERVER
# =============================================================================

class WebhookServer:
    """FastAPI webhook server for receiving TradingView alerts"""

    def __init__(self, config: Config, message_queue: queue.Queue):
        self.config = config
        self.message_queue = message_queue
        self.app = FastAPI(title="TradingView Webhook Server")
        self._setup_routes()
        self.server = None
        self.server_thread = None

    def _setup_routes(self):
        """Setup API routes"""

        @self.app.post("/webhook")
        async def webhook(request: Request):
            try:
                body = await request.json()

                # Validate secret key
                if body.get('secret') != self.config.webhook_secret:
                    logger.warning("Invalid secret key received")
                    raise HTTPException(status_code=401, detail="Invalid secret key")

                # Parse payload
                payload = WebhookPayload(**body)

                # Add to message queue for processing
                self.message_queue.put(('webhook', payload))

                logger.info(f"Webhook received: {payload.action} {payload.side} {payload.symbol}")

                return {"status": "received", "action": payload.action}

            except Exception as e:
                logger.error(f"Webhook error: {e}")
                raise HTTPException(status_code=400, detail=str(e))

        @self.app.get("/health")
        async def health():
            return {"status": "healthy", "timestamp": datetime.now().isoformat()}

        @self.app.get("/")
        async def root():
            return {"message": "TradingView Webhook Server", "status": "running"}

    def start(self):
        """Start the webhook server in a separate thread"""
        def run():
            config = uvicorn.Config(
                self.app,
                host="0.0.0.0",
                port=self.config.webhook_port,
                log_level="warning"
            )
            self.server = uvicorn.Server(config)
            asyncio.run(self.server.serve())

        self.server_thread = threading.Thread(target=run, daemon=True)
        self.server_thread.start()
        logger.info(f"Webhook server started on port {self.config.webhook_port}")

    def stop(self):
        """Stop the webhook server"""
        if self.server:
            self.server.should_exit = True
            logger.info("Webhook server stopped")


# =============================================================================
# NGROK MANAGER
# =============================================================================

class NgrokManager:
    """Manage ngrok tunnel"""

    def __init__(self, config: Config):
        self.config = config
        self.process = None
        self.public_url = None

    def start(self) -> Optional[str]:
        """Start ngrok tunnel and return public URL"""
        try:
            # Set auth token if provided
            if self.config.ngrok_auth_token:
                subprocess.run(
                    ['ngrok', 'config', 'add-authtoken', self.config.ngrok_auth_token],
                    capture_output=True
                )

            # Start ngrok
            self.process = subprocess.Popen(
                ['ngrok', 'http', str(self.config.webhook_port)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE
            )

            # Wait for ngrok to start
            time.sleep(2)

            # Get public URL from ngrok API
            try:
                response = requests.get('http://localhost:4040/api/tunnels')
                if response.status_code == 200:
                    tunnels = response.json().get('tunnels', [])
                    for tunnel in tunnels:
                        if tunnel.get('proto') == 'https':
                            self.public_url = tunnel.get('public_url')
                            break
                    if not self.public_url and tunnels:
                        self.public_url = tunnels[0].get('public_url')
            except:
                pass

            if self.public_url:
                logger.info(f"ngrok tunnel started: {self.public_url}")
            else:
                logger.warning("ngrok started but could not get public URL")

            return self.public_url

        except FileNotFoundError:
            logger.error("ngrok not found. Please install ngrok first.")
            return None
        except Exception as e:
            logger.error(f"Error starting ngrok: {e}")
            return None

    def stop(self):
        """Stop ngrok tunnel"""
        if self.process:
            self.process.terminate()
            self.process = None
            self.public_url = None
            logger.info("ngrok tunnel stopped")

    def get_url(self) -> Optional[str]:
        """Get current public URL"""
        return self.public_url


# =============================================================================
# GUI APPLICATION
# =============================================================================

class TradingAutomationGUI:
    """Main GUI application"""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("TradingView to TopstepX Automation")
        self.root.geometry("1000x700")
        self.root.minsize(800, 600)

        # Initialize components
        self.config = Config()
        self.load_config()

        self.message_queue = queue.Queue()
        self.api_client = TopstepXClient(self.config)
        self.webhook_server = WebhookServer(self.config, self.message_queue)
        self.ngrok_manager = NgrokManager(self.config)

        # State tracking
        self.server_running = False
        self.current_position: Optional[Position] = None
        self.trade_history: List[Trade] = []
        self.daily_pnl = 0.0
        self.signal_log: List[Dict] = []

        # Create GUI
        self._create_menu()
        self._create_main_layout()

        # Start message processing
        self._process_messages()

        # Set up closing handler
        self.root.protocol("WM_DELETE_WINDOW", self._on_closing)

    def load_config(self):
        """Load configuration from file"""
        config_file = "config.json"
        if os.path.exists(config_file):
            try:
                with open(config_file, 'r') as f:
                    data = json.load(f)
                    for key, value in data.items():
                        if hasattr(self.config, key):
                            setattr(self.config, key, value)
                logger.info("Configuration loaded")
            except Exception as e:
                logger.error(f"Error loading config: {e}")

    def save_config(self):
        """Save configuration to file"""
        config_file = "config.json"
        try:
            with open(config_file, 'w') as f:
                json.dump(asdict(self.config), f, indent=2)
            logger.info("Configuration saved")
        except Exception as e:
            logger.error(f"Error saving config: {e}")

    def _create_menu(self):
        """Create menu bar"""
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)

        # File menu
        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="File", menu=file_menu)
        file_menu.add_command(label="Save Config", command=self.save_config)
        file_menu.add_command(label="Reload Config", command=self.load_config)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self._on_closing)

        # Help menu
        help_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Help", menu=help_menu)
        help_menu.add_command(label="About", command=self._show_about)

    def _create_main_layout(self):
        """Create main layout with notebook tabs"""
        # Create notebook for tabs
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Create tabs
        self._create_control_tab()
        self._create_settings_tab()
        self._create_positions_tab()
        self._create_orders_tab()
        self._create_logs_tab()

        # Status bar at bottom
        self._create_status_bar()

    def _create_control_tab(self):
        """Create Control Panel tab"""
        control_frame = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(control_frame, text="Control")

        # Status section
        status_frame = ttk.LabelFrame(control_frame, text="Status", padding=10)
        status_frame.pack(fill=tk.X, pady=5)

        # Connection status
        conn_frame = ttk.Frame(status_frame)
        conn_frame.pack(fill=tk.X, pady=2)

        ttk.Label(conn_frame, text="API Status:").pack(side=tk.LEFT)
        self.api_status_label = ttk.Label(conn_frame, text="Disconnected", foreground="red")
        self.api_status_label.pack(side=tk.LEFT, padx=10)

        ttk.Label(conn_frame, text="Server:").pack(side=tk.LEFT, padx=(20, 0))
        self.server_status_label = ttk.Label(conn_frame, text="Stopped", foreground="red")
        self.server_status_label.pack(side=tk.LEFT, padx=10)

        # Daily P&L
        pnl_frame = ttk.Frame(status_frame)
        pnl_frame.pack(fill=tk.X, pady=2)

        ttk.Label(pnl_frame, text="Daily P&L:").pack(side=tk.LEFT)
        self.pnl_label = ttk.Label(pnl_frame, text="$0.00", font=('TkDefaultFont', 12, 'bold'))
        self.pnl_label.pack(side=tk.LEFT, padx=10)

        # Server controls
        server_frame = ttk.LabelFrame(control_frame, text="Server Controls", padding=10)
        server_frame.pack(fill=tk.X, pady=5)

        btn_frame = ttk.Frame(server_frame)
        btn_frame.pack(fill=tk.X)

        self.start_btn = ttk.Button(btn_frame, text="Start Server", command=self._start_server)
        self.start_btn.pack(side=tk.LEFT, padx=5)

        self.stop_btn = ttk.Button(btn_frame, text="Stop Server", command=self._stop_server, state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT, padx=5)

        self.restart_btn = ttk.Button(btn_frame, text="Restart", command=self._restart_server, state=tk.DISABLED)
        self.restart_btn.pack(side=tk.LEFT, padx=5)

        # ngrok URL section
        ngrok_frame = ttk.LabelFrame(control_frame, text="ngrok URL", padding=10)
        ngrok_frame.pack(fill=tk.X, pady=5)

        url_frame = ttk.Frame(ngrok_frame)
        url_frame.pack(fill=tk.X)

        self.ngrok_url_var = tk.StringVar(value="Not running")
        self.ngrok_url_entry = ttk.Entry(url_frame, textvariable=self.ngrok_url_var, state='readonly', width=50)
        self.ngrok_url_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.copy_url_btn = ttk.Button(url_frame, text="Copy", command=self._copy_ngrok_url)
        self.copy_url_btn.pack(side=tk.LEFT, padx=5)

        # Current position display
        pos_frame = ttk.LabelFrame(control_frame, text="Current Position", padding=10)
        pos_frame.pack(fill=tk.X, pady=5)

        self.position_label = ttk.Label(pos_frame, text="No Position", font=('TkDefaultFont', 11))
        self.position_label.pack(anchor=tk.W)

        self.sl_tp_label = ttk.Label(pos_frame, text="")
        self.sl_tp_label.pack(anchor=tk.W)

        # Manual controls
        manual_frame = ttk.LabelFrame(control_frame, text="Manual Controls", padding=10)
        manual_frame.pack(fill=tk.X, pady=5)

        manual_btn_frame = ttk.Frame(manual_frame)
        manual_btn_frame.pack(fill=tk.X)

        self.buy_btn = ttk.Button(manual_btn_frame, text="BUY", command=lambda: self._manual_order("long"))
        self.buy_btn.pack(side=tk.LEFT, padx=5)

        self.sell_btn = ttk.Button(manual_btn_frame, text="SELL", command=lambda: self._manual_order("short"))
        self.sell_btn.pack(side=tk.LEFT, padx=5)

        self.close_btn = ttk.Button(manual_btn_frame, text="Close Position", command=self._close_position)
        self.close_btn.pack(side=tk.LEFT, padx=5)

        self.flatten_btn = ttk.Button(
            manual_btn_frame,
            text="FLATTEN ALL",
            command=self._flatten_all,
            style='Danger.TButton'
        )
        self.flatten_btn.pack(side=tk.RIGHT, padx=5)

        # Style for danger button
        style = ttk.Style()
        style.configure('Danger.TButton', foreground='red')

    def _create_settings_tab(self):
        """Create Settings tab"""
        settings_frame = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(settings_frame, text="Settings")

        # Create scrollable frame
        canvas = tk.Canvas(settings_frame)
        scrollbar = ttk.Scrollbar(settings_frame, orient="vertical", command=canvas.yview)
        scrollable_frame = ttk.Frame(canvas)

        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # API Settings
        api_frame = ttk.LabelFrame(scrollable_frame, text="API Settings", padding=10)
        api_frame.pack(fill=tk.X, pady=5, padx=5)

        # API URL
        ttk.Label(api_frame, text="API URL:").grid(row=0, column=0, sticky=tk.W, pady=2)
        self.api_url_var = tk.StringVar(value=self.config.api_url)
        ttk.Entry(api_frame, textvariable=self.api_url_var, width=50).grid(row=0, column=1, pady=2, padx=5)

        # API Key
        ttk.Label(api_frame, text="API Key:").grid(row=1, column=0, sticky=tk.W, pady=2)
        self.api_key_var = tk.StringVar(value=self.config.api_key)
        ttk.Entry(api_frame, textvariable=self.api_key_var, width=50, show="*").grid(row=1, column=1, pady=2, padx=5)

        # Account ID
        ttk.Label(api_frame, text="Account ID:").grid(row=2, column=0, sticky=tk.W, pady=2)
        self.account_id_var = tk.StringVar(value=self.config.account_id)
        ttk.Entry(api_frame, textvariable=self.account_id_var, width=50).grid(row=2, column=1, pady=2, padx=5)

        # Webhook Settings
        webhook_frame = ttk.LabelFrame(scrollable_frame, text="Webhook Settings", padding=10)
        webhook_frame.pack(fill=tk.X, pady=5, padx=5)

        ttk.Label(webhook_frame, text="Port:").grid(row=0, column=0, sticky=tk.W, pady=2)
        self.webhook_port_var = tk.IntVar(value=self.config.webhook_port)
        ttk.Entry(webhook_frame, textvariable=self.webhook_port_var, width=10).grid(row=0, column=1, pady=2, padx=5, sticky=tk.W)

        ttk.Label(webhook_frame, text="Secret Key:").grid(row=1, column=0, sticky=tk.W, pady=2)
        self.webhook_secret_var = tk.StringVar(value=self.config.webhook_secret)
        ttk.Entry(webhook_frame, textvariable=self.webhook_secret_var, width=50).grid(row=1, column=1, pady=2, padx=5)

        # ngrok Settings
        ngrok_settings_frame = ttk.LabelFrame(scrollable_frame, text="ngrok Settings", padding=10)
        ngrok_settings_frame.pack(fill=tk.X, pady=5, padx=5)

        self.use_ngrok_var = tk.BooleanVar(value=self.config.use_ngrok)
        ttk.Checkbutton(ngrok_settings_frame, text="Use ngrok", variable=self.use_ngrok_var).grid(row=0, column=0, columnspan=2, sticky=tk.W, pady=2)

        ttk.Label(ngrok_settings_frame, text="Auth Token:").grid(row=1, column=0, sticky=tk.W, pady=2)
        self.ngrok_token_var = tk.StringVar(value=self.config.ngrok_auth_token)
        ttk.Entry(ngrok_settings_frame, textvariable=self.ngrok_token_var, width=50, show="*").grid(row=1, column=1, pady=2, padx=5)

        # Position Sizing
        sizing_frame = ttk.LabelFrame(scrollable_frame, text="Position Sizing", padding=10)
        sizing_frame.pack(fill=tk.X, pady=5, padx=5)

        ttk.Label(sizing_frame, text="Night Contracts (16:00-07:00):").grid(row=0, column=0, sticky=tk.W, pady=2)
        self.night_contracts_var = tk.IntVar(value=self.config.night_contracts)
        ttk.Spinbox(sizing_frame, from_=1, to=100, textvariable=self.night_contracts_var, width=10).grid(row=0, column=1, pady=2, padx=5, sticky=tk.W)

        ttk.Label(sizing_frame, text="Day Contracts (07:00-16:00):").grid(row=1, column=0, sticky=tk.W, pady=2)
        self.day_contracts_var = tk.IntVar(value=self.config.day_contracts)
        ttk.Spinbox(sizing_frame, from_=1, to=100, textvariable=self.day_contracts_var, width=10).grid(row=1, column=1, pady=2, padx=5, sticky=tk.W)

        # Risk Management
        risk_frame = ttk.LabelFrame(scrollable_frame, text="Risk Management", padding=10)
        risk_frame.pack(fill=tk.X, pady=5, padx=5)

        ttk.Label(risk_frame, text="Daily Loss Limit ($):").grid(row=0, column=0, sticky=tk.W, pady=2)
        self.daily_loss_var = tk.DoubleVar(value=self.config.daily_loss_limit)
        ttk.Entry(risk_frame, textvariable=self.daily_loss_var, width=15).grid(row=0, column=1, pady=2, padx=5, sticky=tk.W)

        ttk.Label(risk_frame, text="Max SL Points:").grid(row=1, column=0, sticky=tk.W, pady=2)
        self.max_sl_var = tk.DoubleVar(value=self.config.max_sl_points)
        ttk.Entry(risk_frame, textvariable=self.max_sl_var, width=15).grid(row=1, column=1, pady=2, padx=5, sticky=tk.W)

        ttk.Label(risk_frame, text="Reduced SL Points:").grid(row=2, column=0, sticky=tk.W, pady=2)
        self.reduced_sl_var = tk.DoubleVar(value=self.config.reduced_sl_points)
        ttk.Entry(risk_frame, textvariable=self.reduced_sl_var, width=15).grid(row=2, column=1, pady=2, padx=5, sticky=tk.W)

        # Save button
        btn_frame = ttk.Frame(scrollable_frame)
        btn_frame.pack(fill=tk.X, pady=10, padx=5)

        ttk.Button(btn_frame, text="Save Settings", command=self._save_settings).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Test Connection", command=self._test_connection).pack(side=tk.LEFT, padx=5)

    def _create_positions_tab(self):
        """Create Positions tab"""
        positions_frame = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(positions_frame, text="Positions")

        # Positions treeview
        columns = ('Symbol', 'Side', 'Qty', 'Entry', 'SL', 'TP', 'P&L')
        self.positions_tree = ttk.Treeview(positions_frame, columns=columns, show='headings', height=10)

        for col in columns:
            self.positions_tree.heading(col, text=col)
            self.positions_tree.column(col, width=100)

        self.positions_tree.pack(fill=tk.BOTH, expand=True)

        # Scrollbar
        scrollbar = ttk.Scrollbar(positions_frame, orient=tk.VERTICAL, command=self.positions_tree.yview)
        self.positions_tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Refresh button
        ttk.Button(positions_frame, text="Refresh", command=self._refresh_positions).pack(pady=5)

    def _create_orders_tab(self):
        """Create Orders tab"""
        orders_frame = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(orders_frame, text="Orders")

        # Orders treeview
        columns = ('Order ID', 'Symbol', 'Side', 'Type', 'Qty', 'Price', 'Status')
        self.orders_tree = ttk.Treeview(orders_frame, columns=columns, show='headings', height=10)

        for col in columns:
            self.orders_tree.heading(col, text=col)
            self.orders_tree.column(col, width=100)

        self.orders_tree.pack(fill=tk.BOTH, expand=True)

        # Control buttons
        btn_frame = ttk.Frame(orders_frame)
        btn_frame.pack(fill=tk.X, pady=5)

        ttk.Button(btn_frame, text="Refresh", command=self._refresh_orders).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Cancel Selected", command=self._cancel_selected_order).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="Cancel All", command=self._cancel_all_orders).pack(side=tk.LEFT, padx=5)

    def _create_logs_tab(self):
        """Create Logs tab with signal history"""
        logs_frame = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(logs_frame, text="Logs")

        # Signal log
        signal_frame = ttk.LabelFrame(logs_frame, text="Signal Log (with Rejection Reasons)", padding=5)
        signal_frame.pack(fill=tk.BOTH, expand=True, pady=5)

        # Signal treeview
        columns = ('Time', 'Action', 'Side', 'Symbol', 'Qty', 'Status', 'Reason')
        self.signal_tree = ttk.Treeview(signal_frame, columns=columns, show='headings', height=15)

        self.signal_tree.heading('Time', text='Time')
        self.signal_tree.heading('Action', text='Action')
        self.signal_tree.heading('Side', text='Side')
        self.signal_tree.heading('Symbol', text='Symbol')
        self.signal_tree.heading('Qty', text='Qty')
        self.signal_tree.heading('Status', text='Status')
        self.signal_tree.heading('Reason', text='Reason')

        self.signal_tree.column('Time', width=150)
        self.signal_tree.column('Action', width=80)
        self.signal_tree.column('Side', width=60)
        self.signal_tree.column('Symbol', width=100)
        self.signal_tree.column('Qty', width=50)
        self.signal_tree.column('Status', width=80)
        self.signal_tree.column('Reason', width=200)

        scrollbar = ttk.Scrollbar(signal_frame, orient=tk.VERTICAL, command=self.signal_tree.yview)
        self.signal_tree.configure(yscrollcommand=scrollbar.set)

        self.signal_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Application log
        log_text_frame = ttk.LabelFrame(logs_frame, text="Application Log", padding=5)
        log_text_frame.pack(fill=tk.BOTH, expand=True, pady=5)

        self.log_text = scrolledtext.ScrolledText(log_text_frame, height=10, state=tk.DISABLED)
        self.log_text.pack(fill=tk.BOTH, expand=True)

        # Clear logs button
        ttk.Button(logs_frame, text="Clear Logs", command=self._clear_logs).pack(pady=5)

    def _create_status_bar(self):
        """Create status bar at bottom of window"""
        status_frame = ttk.Frame(self.root)
        status_frame.pack(fill=tk.X, side=tk.BOTTOM)

        self.status_var = tk.StringVar(value="Ready")
        status_label = ttk.Label(status_frame, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W)
        status_label.pack(fill=tk.X, padx=5, pady=2)

    # ==========================================================================
    # EVENT HANDLERS
    # ==========================================================================

    def _start_server(self):
        """Start webhook server and ngrok"""
        try:
            # Update config from settings
            self._save_settings()

            # Start webhook server
            self.webhook_server.start()
            self.server_running = True

            # Start ngrok if enabled
            if self.config.use_ngrok:
                url = self.ngrok_manager.start()
                if url:
                    self.ngrok_url_var.set(url + "/webhook")
                else:
                    self.ngrok_url_var.set("ngrok failed - check installation")
            else:
                self.ngrok_url_var.set(f"http://localhost:{self.config.webhook_port}/webhook")

            # Update UI
            self.start_btn.config(state=tk.DISABLED)
            self.stop_btn.config(state=tk.NORMAL)
            self.restart_btn.config(state=tk.NORMAL)
            self.server_status_label.config(text="Running", foreground="green")

            self._log("Server started successfully")
            self.status_var.set("Server running")

        except Exception as e:
            self._log(f"Error starting server: {e}")
            messagebox.showerror("Error", f"Failed to start server: {e}")

    def _stop_server(self):
        """Stop webhook server and ngrok"""
        try:
            self.webhook_server.stop()
            self.ngrok_manager.stop()
            self.server_running = False

            # Update UI
            self.start_btn.config(state=tk.NORMAL)
            self.stop_btn.config(state=tk.DISABLED)
            self.restart_btn.config(state=tk.DISABLED)
            self.server_status_label.config(text="Stopped", foreground="red")
            self.ngrok_url_var.set("Not running")

            self._log("Server stopped")
            self.status_var.set("Server stopped")

        except Exception as e:
            self._log(f"Error stopping server: {e}")

    def _restart_server(self):
        """Restart the server"""
        self._stop_server()
        time.sleep(1)
        self._start_server()

    def _copy_ngrok_url(self):
        """Copy ngrok URL to clipboard"""
        url = self.ngrok_url_var.get()
        if url and url != "Not running":
            self.root.clipboard_clear()
            self.root.clipboard_append(url)
            self.status_var.set("URL copied to clipboard")

    def _save_settings(self):
        """Save settings from GUI to config"""
        self.config.api_url = self.api_url_var.get()
        self.config.api_key = self.api_key_var.get()
        self.config.account_id = self.account_id_var.get()
        self.config.webhook_port = self.webhook_port_var.get()
        self.config.webhook_secret = self.webhook_secret_var.get()
        self.config.use_ngrok = self.use_ngrok_var.get()
        self.config.ngrok_auth_token = self.ngrok_token_var.get()
        self.config.night_contracts = self.night_contracts_var.get()
        self.config.day_contracts = self.day_contracts_var.get()
        self.config.daily_loss_limit = self.daily_loss_var.get()
        self.config.max_sl_points = self.max_sl_var.get()
        self.config.reduced_sl_points = self.reduced_sl_var.get()

        # Update API client
        self.api_client = TopstepXClient(self.config)

        self.save_config()
        self.status_var.set("Settings saved")

    def _test_connection(self):
        """Test API connection"""
        self._save_settings()

        if self.api_client.connect():
            self.api_status_label.config(text="Connected", foreground="green")
            messagebox.showinfo("Success", "Successfully connected to TopstepX API")
        else:
            self.api_status_label.config(text="Failed", foreground="red")
            messagebox.showerror("Error", "Failed to connect to TopstepX API")

    def _manual_order(self, side: str):
        """Place manual order"""
        # Simple dialog for manual order
        dialog = tk.Toplevel(self.root)
        dialog.title(f"Manual {side.upper()} Order")
        dialog.geometry("300x200")
        dialog.transient(self.root)
        dialog.grab_set()

        ttk.Label(dialog, text="Symbol:").pack(pady=5)
        symbol_var = tk.StringVar(value="MNQ1!")
        ttk.Entry(dialog, textvariable=symbol_var).pack()

        ttk.Label(dialog, text="Quantity:").pack(pady=5)
        qty_var = tk.IntVar(value=1)
        ttk.Spinbox(dialog, from_=1, to=100, textvariable=qty_var).pack()

        def place():
            result = self.api_client.place_order(
                symbol=symbol_var.get(),
                side=side,
                quantity=qty_var.get()
            )
            if result:
                self._log(f"Manual {side} order placed: {qty_var.get()} {symbol_var.get()}")
                self._add_signal_log(
                    action="buy" if side == "long" else "sell",
                    side=side,
                    symbol=symbol_var.get(),
                    quantity=qty_var.get(),
                    status="Executed",
                    reason="Manual order"
                )
            else:
                self._log(f"Manual order failed")
            dialog.destroy()

        ttk.Button(dialog, text="Place Order", command=place).pack(pady=10)

    def _close_position(self):
        """Close current position"""
        if self.current_position:
            if self.api_client.close_position(self.current_position.symbol):
                self._log(f"Position closed: {self.current_position.symbol}")
                self.current_position = None
                self._update_position_display()
        else:
            messagebox.showinfo("Info", "No position to close")

    def _flatten_all(self):
        """Flatten all positions"""
        if messagebox.askyesno("Confirm", "Are you sure you want to flatten ALL positions?"):
            if self.api_client.flatten_all():
                self._log("All positions flattened")
                self.current_position = None
                self._update_position_display()

    def _refresh_positions(self):
        """Refresh positions from API"""
        # Clear existing
        for item in self.positions_tree.get_children():
            self.positions_tree.delete(item)

        # Get positions
        positions = self.api_client.get_positions()
        for pos in positions:
            self.positions_tree.insert('', tk.END, values=(
                pos.get('symbol', ''),
                pos.get('side', ''),
                pos.get('quantity', 0),
                pos.get('averagePrice', 0),
                pos.get('stopLoss', ''),
                pos.get('takeProfit', ''),
                f"${pos.get('unrealizedPnl', 0):.2f}"
            ))

    def _refresh_orders(self):
        """Refresh orders from API"""
        # Clear existing
        for item in self.orders_tree.get_children():
            self.orders_tree.delete(item)

        # Get orders
        orders = self.api_client.get_orders()
        for order in orders:
            self.orders_tree.insert('', tk.END, values=(
                order.get('orderId', ''),
                order.get('symbol', ''),
                order.get('side', ''),
                order.get('orderType', ''),
                order.get('quantity', 0),
                order.get('price', ''),
                order.get('status', '')
            ))

    def _cancel_selected_order(self):
        """Cancel selected order"""
        selection = self.orders_tree.selection()
        if selection:
            # Implementation for cancel
            pass

    def _cancel_all_orders(self):
        """Cancel all orders"""
        if messagebox.askyesno("Confirm", "Cancel all orders?"):
            if self.api_client.cancel_all_orders():
                self._log("All orders cancelled")
                self._refresh_orders()

    def _clear_logs(self):
        """Clear log displays"""
        # Clear signal tree
        for item in self.signal_tree.get_children():
            self.signal_tree.delete(item)

        # Clear log text
        self.log_text.config(state=tk.NORMAL)
        self.log_text.delete(1.0, tk.END)
        self.log_text.config(state=tk.DISABLED)

    def _show_about(self):
        """Show about dialog"""
        messagebox.showinfo(
            "About",
            "TradingView to TopstepX Automation\n\n"
            "Version: 1.0.0\n\n"
            "Connects TradingView webhook alerts to TopstepX (ProjectX) API "
            "for automated trading."
        )

    def _on_closing(self):
        """Handle window closing"""
        if self.server_running:
            self._stop_server()
        self.save_config()
        self.root.destroy()

    # ==========================================================================
    # HELPER METHODS
    # ==========================================================================

    def _process_messages(self):
        """Process messages from the webhook server"""
        try:
            while True:
                try:
                    msg_type, data = self.message_queue.get_nowait()

                    if msg_type == 'webhook':
                        self._handle_webhook(data)

                except queue.Empty:
                    break
        except Exception as e:
            self._log(f"Error processing message: {e}")

        # Schedule next check
        self.root.after(100, self._process_messages)

    def _handle_webhook(self, payload: WebhookPayload):
        """Handle incoming webhook payload"""
        self._log(f"Processing webhook: {payload.action} {payload.side} {payload.symbol}")

        # Check if we should process this signal
        status = "Executed"
        reason = ""

        # Check daily loss limit
        if abs(self.daily_pnl) >= self.config.daily_loss_limit and self.daily_pnl < 0:
            status = "Rejected"
            reason = "Daily loss limit reached"

        # Check if same direction signal (if already in position)
        elif self.current_position and payload.action == "buy" and self.current_position.side == "long":
            if payload.action != "add":  # Allow adding to position
                status = "Rejected"
                reason = "Already in long position"
        elif self.current_position and payload.action == "sell" and self.current_position.side == "short":
            if payload.action != "add":
                status = "Rejected"
                reason = "Already in short position"

        # Get position size based on time
        current_hour = datetime.now().hour
        if current_hour >= 16 or current_hour < 7:
            qty = self.config.night_contracts
        else:
            qty = self.config.day_contracts

        # Use quantity from payload if specified
        if payload.quantity:
            qty = payload.quantity

        # Execute if not rejected
        if status == "Executed":
            if payload.action in ["buy", "sell"]:
                result = self.api_client.place_order(
                    symbol=payload.symbol,
                    side=payload.side,
                    quantity=qty,
                    stop_loss=payload.stop_loss,
                    take_profit=payload.take_profit
                )

                if result:
                    # Update current position
                    self.current_position = Position(
                        symbol=payload.symbol,
                        side=payload.side,
                        quantity=qty,
                        entry_price=payload.entry_price or 0,
                        stop_loss=payload.stop_loss or 0,
                        take_profit=payload.take_profit or 0,
                        timestamp=datetime.now()
                    )
                    self._update_position_display()
                    reason = f"Entry @ {payload.entry_price}"
                else:
                    status = "Failed"
                    reason = "API error"

            elif payload.action == "close":
                if self.api_client.close_position(payload.symbol):
                    self.current_position = None
                    self._update_position_display()
                    reason = f"Closed @ {payload.exit_price}"
                else:
                    status = "Failed"
                    reason = "API error"

            elif payload.action == "exit":
                if self.api_client.close_position(payload.symbol):
                    # Calculate P&L
                    if self.current_position:
                        pnl = self._calculate_pnl(payload)
                        self.daily_pnl += pnl
                        self._update_pnl_display()

                    self.current_position = None
                    self._update_position_display()
                    reason = f"{payload.reason} @ {payload.exit_price}"
                else:
                    status = "Failed"
                    reason = "API error"

            elif payload.action == "update_sl":
                # Update stop loss on existing order
                reason = f"SL updated to {payload.stop_loss} ({payload.reason})"
                if self.current_position:
                    self.current_position.stop_loss = payload.stop_loss
                    self._update_position_display()

            elif payload.action == "add":
                # Pyramid - add to position
                result = self.api_client.place_order(
                    symbol=payload.symbol,
                    side=payload.side,
                    quantity=qty,
                    stop_loss=payload.stop_loss
                )
                if result and self.current_position:
                    self.current_position.quantity += qty
                    self.current_position.pyramid_level = payload.pyramid_level or 0
                    self._update_position_display()
                    reason = f"Pyramid level {payload.pyramid_level}"

        # Add to signal log
        self._add_signal_log(
            action=payload.action,
            side=payload.side,
            symbol=payload.symbol,
            quantity=qty,
            status=status,
            reason=reason
        )

    def _calculate_pnl(self, payload: WebhookPayload) -> float:
        """Calculate P&L for closed position"""
        if not self.current_position or not payload.exit_price:
            return 0.0

        entry = self.current_position.entry_price
        exit_price = payload.exit_price
        qty = self.current_position.quantity

        if self.current_position.side == "long":
            pnl = (exit_price - entry) * qty
        else:
            pnl = (entry - exit_price) * qty

        # Multiply by tick value (approximate for MNQ)
        pnl *= 2  # $2 per tick for MNQ

        return pnl

    def _update_position_display(self):
        """Update position display in control panel"""
        if self.current_position:
            self.position_label.config(
                text=f"{self.current_position.side.upper()} {self.current_position.quantity} {self.current_position.symbol} @ {self.current_position.entry_price:.2f}"
            )
            self.sl_tp_label.config(
                text=f"SL: {self.current_position.stop_loss:.2f}  |  TP: {self.current_position.take_profit:.2f}"
            )
        else:
            self.position_label.config(text="No Position")
            self.sl_tp_label.config(text="")

    def _update_pnl_display(self):
        """Update P&L display"""
        color = "green" if self.daily_pnl >= 0 else "red"
        self.pnl_label.config(text=f"${self.daily_pnl:.2f}", foreground=color)

    def _add_signal_log(self, action: str, side: str, symbol: str, quantity: int, status: str, reason: str):
        """Add entry to signal log"""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # Determine tag based on status
        if status == "Executed":
            tag = "executed"
        elif status == "Rejected":
            tag = "rejected"
        else:
            tag = "failed"

        # Insert at beginning
        self.signal_tree.insert('', 0, values=(
            timestamp, action, side, symbol, quantity, status, reason
        ), tags=(tag,))

        # Configure tags for colors
        self.signal_tree.tag_configure("executed", foreground="green")
        self.signal_tree.tag_configure("rejected", foreground="orange")
        self.signal_tree.tag_configure("failed", foreground="red")

        # Keep log entry
        self.signal_log.append({
            'timestamp': timestamp,
            'action': action,
            'side': side,
            'symbol': symbol,
            'quantity': quantity,
            'status': status,
            'reason': reason
        })

    def _log(self, message: str):
        """Add message to application log"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        log_entry = f"[{timestamp}] {message}\n"

        self.log_text.config(state=tk.NORMAL)
        self.log_text.insert(tk.END, log_entry)
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)

        logger.info(message)

    def run(self):
        """Start the GUI application"""
        self.root.mainloop()


# =============================================================================
# MAIN ENTRY POINT
# =============================================================================

def main():
    """Main entry point"""
    app = TradingAutomationGUI()
    app.run()


if __name__ == "__main__":
    main()
