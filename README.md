# ☁️ CloudVault — Flask + AWS S3 Cloud Storage

A full-stack cloud file storage application built with **Python/Flask**, **MongoDB Atlas**, and **AWS S3**. Supports Google OAuth login, folder management, file upload/download/share, and OTP-based email verification.

---

## ✨ Features

- 📁 Upload, download, rename, move, and delete files
- 🗂️ Folder creation and nested folder management
- 🔐 JWT authentication + Google OAuth (one-click sign-in)
- 📧 Email OTP verification via SMTP
- ☁️ Files stored on AWS S3 (pre-signed URLs for secure access)
- 🚀 Production-ready: Gunicorn + Nginx + systemd on EC2

---

## 🗂️ Project Structure

```
cloud-storage-flask/
├── app.py                  # Flask app factory + static file serving
├── wsgi.py                 # Gunicorn entry point
├── requirements.txt        # Python dependencies
├── .env.example            # Environment variable template
├── config/
│   ├── db.py               # PyMongo init
│   └── s3.py               # boto3 S3 client
├── models/
│   ├── user.py
│   ├── file.py
│   └── folder.py
├── middleware/
│   └── auth.py             # JWT @protect decorator
├── routes/
│   ├── auth_routes.py      # /api/auth/*
│   ├── file_routes.py      # /api/files/*
│   └── folder_routes.py    # /api/folders/*
├── utils/
│   └── email_service.py    # SMTP OTP email
├── frontend/               # Static HTML/CSS/JS
└── deploy/
    ├── deploy.sh           # One-shot EC2 deployment script
    ├── nginx.conf          # Nginx reverse-proxy config
    └── cloudvault.service  # systemd service for Gunicorn
```

---

## ⚙️ Tech Stack

| Layer       | Technology                     |
|-------------|-------------------------------|
| Backend     | Python 3, Flask, flask-cors   |
| Database    | MongoDB Atlas (PyMongo)       |
| Storage     | AWS S3 (boto3)                |
| Auth        | JWT (PyJWT) + Google OAuth    |
| Email       | SMTP via smtplib              |
| Server      | Gunicorn + Nginx (EC2)        |
| Frontend    | Vanilla HTML / CSS / JS       |

---

## 🚀 Local Development

### 1. Clone the repo
```bash
git clone https://github.com/YOUR_USERNAME/cloud-storage-flask.git
cd cloud-storage-flask
```

### 2. Create a virtual environment
```bash
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
```

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### 4. Configure environment variables
```bash
cp .env.example .env
```

Edit `.env` and fill in all values (see [Environment Variables](#-environment-variables) below).

### 5. Configure Google Client ID in the frontend

Open `frontend/index.html` and replace the placeholder:
```html
data-client_id="YOUR_GOOGLE_CLIENT_ID"
```
with your actual Google OAuth Client ID from [Google Cloud Console](https://console.cloud.google.com/).

### 6. Run
```bash
python app.py
# → http://localhost:5000
```

---

## 🔑 Environment Variables

Copy `.env.example` → `.env` and fill in each value:

| Variable          | Description                                      |
|-------------------|--------------------------------------------------|
| `PORT`            | Server port (default: `5000`)                    |
| `FLASK_ENV`       | `development` or `production`                    |
| `MONGO_URI`       | MongoDB Atlas connection string                  |
| `JWT_SECRET`      | Long random string for signing JWT tokens        |
| `AWS_ACCESS_KEY`  | IAM user access key                              |
| `AWS_SECRET_KEY`  | IAM user secret key                              |
| `AWS_REGION`      | S3 bucket region (e.g. `ap-south-1`)             |
| `AWS_BUCKET_NAME` | S3 bucket name                                   |
| `GOOGLE_CLIENT_ID`| OAuth 2.0 client ID from Google Cloud Console    |
| `SMTP_HOST`       | SMTP server (e.g. `smtp.gmail.com`)              |
| `SMTP_PORT`       | SMTP port (e.g. `587`)                           |
| `SMTP_USER`       | Sender email address                             |
| `SMTP_PASS`       | Gmail App Password (not your regular password)   |
| `SMTP_FROM`       | Display name + email for outgoing mail           |
| `MAX_FILE_SIZE_MB`| Max upload size in MB (default: `500`)           |

> ⚠️ **Never commit your real `.env` file.** It is listed in `.gitignore`.

---

## ☁️ AWS EC2 Deployment

### Prerequisites
- EC2 instance running **Ubuntu 22.04 LTS**
- Security Group inbound rules: Port 22 (SSH), 80 (HTTP), 443 (HTTPS optional)
- MongoDB Atlas URI
- AWS S3 bucket + IAM user with S3 permissions

### Steps

```bash
# 1. SSH into your instance
ssh -i your-key.pem ubuntu@<EC2_IP>

# 2. Clone the project
git clone https://github.com/YOUR_USERNAME/cloud-storage-flask.git
cd cloud-storage-flask

# 3. Set up your .env
cp .env.example .env
nano .env   # fill in all values

# 4. Run the deployment script
chmod +x deploy/deploy.sh
./deploy/deploy.sh
```

The script installs Python, Nginx, Gunicorn, configures systemd, and starts the app on port 80.

### Useful Commands

```bash
sudo systemctl status cloudvault      # Check app status
sudo journalctl -u cloudvault -f      # Live logs
sudo systemctl restart cloudvault     # Restart

# After a git pull:
git pull && source venv/bin/activate && pip install -r requirements.txt
sudo systemctl restart cloudvault
```

---

## 🔒 IAM Policy for S3 (least privilege)

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["s3:PutObject", "s3:GetObject", "s3:DeleteObject"],
      "Resource": "arn:aws:s3:::YOUR_BUCKET_NAME/*"
    }
  ]
}
```

---

## 🔐 HTTPS with Let's Encrypt (optional)

```bash
sudo apt install certbot python3-certbot-nginx -y
sudo certbot --nginx -d yourdomain.com
```

---

## 📄 License

MIT — feel free to use and modify.
