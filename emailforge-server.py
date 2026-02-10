#!/usr/bin/env python3
"""
EmailForge SMTP Server (VPS Edition)
=====================================
Host this on your VPS to send emails from the EmailForge web app.

Setup:
  1. pip install flask flask-cors gunicorn
  2. Configure SMTP and security settings below
  3. Run with: gunicorn -b 0.0.0.0:5555 emailforge-server:app
  4. Set up reverse proxy with Nginx + SSL (recommended)

For production, use a process manager like systemd or supervisor.
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import ssl
import os
from functools import wraps

app = Flask(__name__)

# ============================================
# CONFIGURATION
# ============================================

# CORS - Allowed origins (your hosted EmailForge domain)
ALLOWED_ORIGINS = [
    "https://mailer.archysys.com",
    "http://localhost:5500",      # Local dev
    "http://127.0.0.1:5500",      # Local dev
    "null",                        # File:// protocol
]

# API Key for authentication (optional but recommended)
# Set to None to disable API key requirement
# Generate a random key: python -c "import secrets; print(secrets.token_urlsafe(32))"
API_KEY = os.environ.get("EMAILFORGE_API_KEY", None)  # Set via env var or hardcode

# SMTP Configuration
SMTP_CONFIG = {
    # Gmail example (use App Password)
    "host": "smtp.gmail.com",
    "port": 587,
    "use_tls": True,
    "username": "your.email@gmail.com",
    "password": "your-app-password",  # 16-char app password
    "from_email": "your.email@gmail.com",
    "from_name": "EmailForge",
    
    # Outlook/Office365:
    # "host": "smtp.office365.com",
    # "port": 587,
    # "use_tls": True,
    
    # Custom SMTP:
    # "host": "mail.yourdomain.com",
    # "port": 587,
    # "use_tls": True,
}

# Rate limiting (simple in-memory, resets on restart)
RATE_LIMIT = {
    "enabled": True,
    "max_emails_per_hour": 50,
}

# ============================================
# END CONFIGURATION
# ============================================

# Setup CORS
CORS(app, origins=ALLOWED_ORIGINS, supports_credentials=True)

# Simple rate limiter storage
rate_limit_store = {}

def check_rate_limit(identifier):
    """Simple rate limiting by IP or email."""
    if not RATE_LIMIT["enabled"]:
        return True
    
    import time
    current_hour = int(time.time() / 3600)
    key = f"{identifier}:{current_hour}"
    
    if key not in rate_limit_store:
        rate_limit_store[key] = 0
    
    if rate_limit_store[key] >= RATE_LIMIT["max_emails_per_hour"]:
        return False
    
    rate_limit_store[key] += 1
    return True

def require_api_key(f):
    """Decorator to require API key authentication."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if API_KEY is None:
            return f(*args, **kwargs)
        
        auth_header = request.headers.get('Authorization', '')
        provided_key = request.headers.get('X-API-Key', '')
        
        # Check Bearer token or X-API-Key header
        if auth_header.startswith('Bearer '):
            provided_key = auth_header[7:]
        
        if provided_key != API_KEY:
            return jsonify({"success": False, "error": "Invalid or missing API key"}), 401
        
        return f(*args, **kwargs)
    return decorated


@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint."""
    return jsonify({
        "status": "ok",
        "message": "EmailForge server is running",
        "auth_required": API_KEY is not None
    })


@app.route('/config', methods=['GET'])
def get_config():
    """Return non-sensitive config info."""
    return jsonify({
        "from_email": SMTP_CONFIG["from_email"],
        "from_name": SMTP_CONFIG["from_name"],
        "host": SMTP_CONFIG["host"],
        "auth_required": API_KEY is not None
    })


@app.route('/send', methods=['POST'])
@require_api_key
def send_email():
    """Send an email with the provided HTML content."""
    try:
        # Get client IP for rate limiting
        client_ip = request.headers.get('X-Forwarded-For', request.remote_addr)
        if ',' in client_ip:
            client_ip = client_ip.split(',')[0].strip()
        
        if not check_rate_limit(client_ip):
            return jsonify({
                "success": False,
                "error": f"Rate limit exceeded. Max {RATE_LIMIT['max_emails_per_hour']} emails per hour."
            }), 429
        
        data = request.json
        to_email = data.get('to_email')
        subject = data.get('subject', 'Email Template Test')
        html_content = data.get('html_content', '')
        
        if not to_email:
            return jsonify({"success": False, "error": "Recipient email is required"}), 400
        
        if not html_content:
            return jsonify({"success": False, "error": "HTML content is required"}), 400
        
        # Create message
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"{SMTP_CONFIG['from_name']} <{SMTP_CONFIG['from_email']}>"
        msg["To"] = to_email
        
        # Plain text fallback
        plain_text = "This email requires an HTML-capable email client."
        msg.attach(MIMEText(plain_text, "plain", "utf-8"))
        msg.attach(MIMEText(html_content, "html", "utf-8"))
        
        # Send email
        context = ssl.create_default_context()
        
        if SMTP_CONFIG["use_tls"]:
            with smtplib.SMTP(SMTP_CONFIG["host"], SMTP_CONFIG["port"]) as server:
                server.starttls(context=context)
                server.login(SMTP_CONFIG["username"], SMTP_CONFIG["password"])
                server.sendmail(SMTP_CONFIG["from_email"], to_email, msg.as_string())
        else:
            with smtplib.SMTP(SMTP_CONFIG["host"], SMTP_CONFIG["port"]) as server:
                if SMTP_CONFIG["username"] and SMTP_CONFIG["password"]:
                    server.login(SMTP_CONFIG["username"], SMTP_CONFIG["password"])
                server.sendmail(SMTP_CONFIG["from_email"], to_email, msg.as_string())
        
        print(f"✓ Email sent to {to_email} from {client_ip}")
        return jsonify({"success": True, "message": f"Email sent to {to_email}"})
    
    except smtplib.SMTPAuthenticationError as e:
        print(f"✗ Auth failed: {e}")
        return jsonify({"success": False, "error": "SMTP authentication failed"}), 401
    
    except smtplib.SMTPException as e:
        print(f"✗ SMTP error: {e}")
        return jsonify({"success": False, "error": f"SMTP error: {str(e)}"}), 500
    
    except Exception as e:
        print(f"✗ Error: {e}")
        return jsonify({"success": False, "error": str(e)}), 500


# Handle preflight requests
@app.after_request
def after_request(response):
    origin = request.headers.get('Origin', '')
    if origin in ALLOWED_ORIGINS or '*' in ALLOWED_ORIGINS:
        response.headers['Access-Control-Allow-Origin'] = origin
        response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, X-API-Key'
        response.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
    return response


if __name__ == '__main__':
    print("""
╔═══════════════════════════════════════════════════════════════╗
║              EmailForge SMTP Server (VPS Edition)             ║
╠═══════════════════════════════════════════════════════════════╣
║  Development server running at: http://0.0.0.0:5555           ║
║                                                               ║
║  For production, use:                                         ║
║    gunicorn -b 0.0.0.0:5555 emailforge-server:app             ║
║                                                               ║
║  API Key Required: """ + ("Yes" if API_KEY else "No") + """                                       ║
║  Allowed Origins: """ + str(len(ALLOWED_ORIGINS)) + """ domains                                 ║
║                                                               ║
║  Press Ctrl+C to stop                                         ║
╚═══════════════════════════════════════════════════════════════╝
""")
    app.run(host='0.0.0.0', port=5555, debug=False)
