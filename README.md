# EmailForge - Self-Hosted Email Template Tester

## Files

| File | Purpose |
|------|---------|
| `index.html` | The EmailForge web app (host on Cloudflare Pages) |
| `emailforge-server.py` | SMTP server (host on your VPS) |
| `emailforge.service` | Systemd service file |
| `nginx-emailforge.conf` | Nginx reverse proxy config |

---

## 1. Host the Web App (mailer.archysys.com)

### Cloudflare Pages (Recommended)

1. Go to [Cloudflare Dashboard](https://dash.cloudflare.com) → Pages
2. Create a project → **Direct Upload**
3. Upload `index.html`
4. Go to **Custom Domains** → Add `mailer.archysys.com`
5. Add DNS record:
   ```
   Type: CNAME
   Name: mailer
   Target: your-project.pages.dev
   ```

---

## 2. Host the SMTP Server (api.mailer.archysys.com)

### On Your VPS

```bash
# 1. Install dependencies
sudo apt update
sudo apt install python3-pip nginx certbot python3-certbot-nginx
pip3 install flask flask-cors gunicorn

# 2. Create directory and copy files
sudo mkdir -p /opt/emailforge
sudo cp emailforge-server.py /opt/emailforge/

# 3. Edit the server config
sudo nano /opt/emailforge/emailforge-server.py
```

### Configure SMTP Settings

Edit `emailforge-server.py`:

```python
SMTP_CONFIG = {
    "host": "smtp.gmail.com",
    "port": 587,
    "use_tls": True,
    "username": "your.email@gmail.com",
    "password": "xxxx-xxxx-xxxx-xxxx",  # Gmail App Password
    "from_email": "your.email@gmail.com",
    "from_name": "EmailForge",
}
```

### Configure Allowed Origins

```python
ALLOWED_ORIGINS = [
    "https://mailer.archysys.com",
]
```

### Set Up as a Service

```bash
# 1. Copy service file
sudo cp emailforge.service /etc/systemd/system/

# 2. Edit the API key
sudo nano /etc/systemd/system/emailforge.service
# Change: Environment="EMAILFORGE_API_KEY=your-secret-key"

# 3. Enable and start
sudo systemctl daemon-reload
sudo systemctl enable emailforge
sudo systemctl start emailforge

# 4. Check status
sudo systemctl status emailforge
```

### Set Up Nginx + SSL

```bash
# 1. Copy nginx config
sudo cp nginx-emailforge.conf /etc/nginx/sites-available/emailforge-api
sudo ln -s /etc/nginx/sites-available/emailforge-api /etc/nginx/sites-enabled/

# 2. Edit server_name to match your domain
sudo nano /etc/nginx/sites-available/emailforge-api

# 3. Get SSL certificate
sudo certbot --nginx -d api.mailer.archysys.com

# 4. Reload nginx
sudo nginx -t
sudo systemctl reload nginx
```

---

## 3. Configure the Web App

1. Open `https://mailer.archysys.com`
2. Click **Send Test**
3. Click the **Edit** icon next to the server URL
4. Enter: `https://api.mailer.archysys.com`
5. Click the checkmark to save

---

## DNS Records Summary

```
mailer.archysys.com     → CNAME → your-project.pages.dev
api.mailer.archysys.com → A     → your-vps-ip
```

---

## Optional: API Key Protection

Generate a secure API key:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
```

Add it to the service file and update `emailforge-server.py`:

```python
API_KEY = "your-generated-key"
```

Then in the web app, you'll need to add the API key header (I can add this feature if you want).

---

## Troubleshooting

### Server won't start
```bash
sudo journalctl -u emailforge -f
```

### CORS errors
- Check `ALLOWED_ORIGINS` includes your exact domain (with https://)
- Check Nginx is passing headers correctly

### Email not sending
- Verify Gmail App Password (not regular password)
- Check firewall allows outbound port 587
- Test SMTP directly:
  ```bash
  python3 -c "import smtplib; s=smtplib.SMTP('smtp.gmail.com',587); s.starttls(); s.login('you@gmail.com','app-password'); print('OK')"
  ```
