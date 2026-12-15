"""
tunnel.py - Quick remote HTTPS access for the Zerodha Trading Bot.

Supports:
  1. ngrok       - pip install pyngrok
  2. Cloudflare  - requires cloudflared.exe in PATH or current directory
  3. Localtunnel - pip install localtunnel (Node.js based, optional)

Usage:
    python tunnel.py               # uses ngrok by default
    python tunnel.py --provider cf # uses Cloudflare tunnel
    python tunnel.py --port 5000   # custom port
"""

import argparse
import subprocess
import sys
import os
import time
import threading
import signal

LOCAL_PORT = int(os.getenv("PORT", 5000))


def start_app_server():
    """Start the Flask app in a background thread via Gunicorn."""
    cmd = [
        sys.executable, "-m", "gunicorn",
        "wsgi:app",
        "--worker-class", "geventwebsocket.gunicorn.workers.GeventWebSocketWorker",
        "-w", "1",
        "--bind", f"127.0.0.1:{LOCAL_PORT}",
        "--timeout", "120",
        "--log-level", "warning",
    ]
    print(f"  [app]  Starting Gunicorn on port {LOCAL_PORT}...")
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    time.sleep(3)  # let gunicorn boot
    return proc


def start_ngrok(port: int):
    """Open an ngrok HTTPS tunnel and print the public URL."""
    try:
        from pyngrok import ngrok, conf
    except ImportError:
        print("\n  [!] pyngrok not installed. Run:  pip install pyngrok")
        sys.exit(1)

    # Read optional auth token from env
    token = os.getenv("NGROK_AUTH_TOKEN")
    if token:
        ngrok.set_auth_token(token)
        print("  [ngrok] Auth token configured from NGROK_AUTH_TOKEN env var")
    else:
        print("  [ngrok] No NGROK_AUTH_TOKEN found - using free tier (limited hours)")

    tunnel = ngrok.connect(port, "http")
    url = tunnel.public_url.replace("http://", "https://")
    print("\n" + "="*65)
    print(f"  Public HTTPS URL  : {url}")
    print(f"  Local app URL     : http://127.0.0.1:{port}")
    print("="*65)
    print("  Press Ctrl+C to stop the tunnel and server\n")
    return tunnel


def start_cloudflare(port: int):
    """Open a Cloudflare Quick Tunnel and print the public URL."""
    cloudflared = "cloudflared"
    cmd = [cloudflared, "tunnel", "--url", f"http://127.0.0.1:{port}"]
    print("  [cloudflare] Starting cloudflared quick tunnel...")
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        for line in proc.stdout:
            print("   ", line.rstrip())
            if "trycloudflare.com" in line or ".cfargotunnel.com" in line:
                url = [w for w in line.split() if "https://" in w]
                if url:
                    print("\n" + "="*65)
                    print(f"  Public HTTPS URL  : {url[0]}")
                    print(f"  Local app URL     : http://127.0.0.1:{port}")
                    print("="*65)
                    print("  Press Ctrl+C to stop\n")
        return proc
    except FileNotFoundError:
        print("\n  [!] cloudflared not found in PATH.")
        print("  Download from: https://github.com/cloudflare/cloudflared/releases")
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description="Zerodha Bot Tunnel Launcher")
    parser.add_argument("--provider", choices=["ngrok", "cf"], default="ngrok",
                        help="Tunnel provider: ngrok (default) or cf (Cloudflare)")
    parser.add_argument("--port", type=int, default=LOCAL_PORT,
                        help=f"Local port to expose (default: {LOCAL_PORT})")
    parser.add_argument("--no-server", action="store_true",
                        help="Skip starting Gunicorn (app already running)")
    args = parser.parse_args()

    print("\n  Zerodha Trading Bot - Remote Tunnel Launcher")
    print("  " + "-"*45)

    app_proc = None
    if not args.no_server:
        app_proc = start_app_server()

    try:
        if args.provider == "ngrok":
            tunnel = start_ngrok(args.port)
            signal.pause() if hasattr(signal, "pause") else input("Press Enter to quit...")
        else:
            cf_proc = start_cloudflare(args.port)
            cf_proc.wait()
    except KeyboardInterrupt:
        print("\n  [stop] Shutting down tunnel and server...")
    finally:
        if app_proc:
            app_proc.terminate()
        try:
            from pyngrok import ngrok
            ngrok.kill()
        except Exception:
            pass
    print("  Done.\n")


if __name__ == "__main__":
    main()
