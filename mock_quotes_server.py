import eventlet
eventlet.monkey_patch()

import socketio
import random
import time
import os
from flask import Flask, jsonify

# Create a Socket.IO server
# async_mode='eventlet' is recommended for best performance
sio = socketio.Server(async_mode='eventlet', cors_allowed_origins='*')
app = Flask(__name__)
app.wsgi_app = socketio.WSGIApp(sio, app.wsgi_app)

# Store subscribed tickers per session
# Map<sid, Set<ticker>>
subscriptions = {}

# Store current prices per ticker (persists across emits)
ticker_prices = {}

# Mock data generator - increments/decrements by 0.1 each time
def get_mock_quote(ticker):
    if ticker not in ticker_prices:
        ticker_prices[ticker] = 100.0  # Start at 100

    # Randomly move price by a random amount between -10 and 10
    ticker_prices[ticker] += random.uniform(-10, 10)
    if ticker_prices[ticker] <= 0:
        ticker_prices[ticker] = 100.0
    ticker_prices[ticker] = round(ticker_prices[ticker], 2)

    return {
        'ticker': ticker,
        'close': ticker_prices[ticker],
        'timestamp': int(time.time() * 1000)
    }

# Background thread to emit quotes
def emit_quotes():
    print("Background task started")
    while True:
        sio.sleep(1)
        # Iterate over all sessions and their subscriptions
        if subscriptions:
            print(f"Emitting for {len(subscriptions)} sessions")
        for sid, tickers in list(subscriptions.items()):
            if not tickers:
                continue
            print(f"Processing subscription for {sid} with {len(tickers)} tickers")
            for ticker in tickers:
                quote = get_mock_quote(ticker)

                # Emit to the specific client
                # Using namespace '/quotes' as implied by the Dart client connecting to url/quotes
                try:
                    print(f"Emitting {ticker} to {sid}")
                    sio.emit('quote', quote, room=sid, namespace='/quotes')
                except Exception as e:
                    print(f"Error emitting to {sid}: {e}")

# Start the background task
print("Starting background task...")
sio.start_background_task(emit_quotes)

@sio.event(namespace='/quotes')
def connect(sid, environ):
    print(f'Client connected: {sid}')
    # Send streamStatus: open
    sio.emit('streamStatus', {'status': 'open', 'timestamp': str(int(time.time() * 1000))}, room=sid, namespace='/quotes')
    subscriptions[sid] = set()

@sio.event(namespace='/quotes')
def disconnect(sid):
    print(f'Client disconnected: {sid}')
    if sid in subscriptions:
        del subscriptions[sid]

@sio.on('subscribe', namespace='/quotes')
def on_subscribe(sid, data):
    print(f'Subscribe received from {sid}: {data}')
    # Expected data: {'market': 'US', 'tickers': ['AAPL', 'TSLA']}
    if isinstance(data, dict) and 'tickers' in data:
        tickers = data['tickers']
        if sid not in subscriptions:
            subscriptions[sid] = set()
        subscriptions[sid].update(tickers)
        print(f'Updated subscriptions for {sid}: {subscriptions[sid]}')

@sio.on('unsubscribe', namespace='/quotes')
def on_unsubscribe(sid, data):
    print(f'Unsubscribe received from {sid}: {data}')
    if isinstance(data, dict) and 'tickers' in data:
        tickers = data['tickers']
        if sid in subscriptions:
            subscriptions[sid].difference_update(tickers)
            print(f'Updated subscriptions for {sid}: {subscriptions[sid]}')

# Also handle HTTP routes if needed (e.g. token)
@app.route('/quotes/token')
def get_token():
    # Return a dummy token for the client to use
    return jsonify({
        'data': {
            'token': 'mock-jwt-token'
        }
    })

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8000))
    print(f'Starting Mock US Equity Quote Server on port {port}...')
    eventlet.wsgi.server(eventlet.listen(('', port)), app)
