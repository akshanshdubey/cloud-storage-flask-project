"""
Email service — mirrors emailService.js using Python's smtplib.
"""
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


def _build_otp_html(name: str, otp: str) -> str:
    digits = list(otp)
    digit_cells = "".join(
        f"""
        <td style="padding:0 5px;">
          <div style="
            width:52px; height:64px;
            background:#1A1D2E;
            border:2px solid #5F6DF0;
            border-radius:12px;
            font-size:32px; font-weight:700;
            color:#FFFFFF;
            text-align:center;
            line-height:64px;
            box-shadow:0 0 18px rgba(95,109,240,0.35);
          ">{d}</div>
        </td>"""
        for d in digits
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"/>
  <meta name="viewport" content="width=device-width,initial-scale=1.0"/>
  <title>Verify your CloudVault account</title>
</head>
<body style="margin:0;padding:0;background:#0F1117;font-family:'Segoe UI',Arial,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="background:#0F1117;min-height:100vh;">
    <tr>
      <td align="center" style="padding:48px 16px;">
        <table width="560" cellpadding="0" cellspacing="0" style="
          background:#1A1D2E; border-radius:20px;
          border:1px solid #2A2D3E; max-width:560px; width:100%;">

          <!-- Header -->
          <tr>
            <td style="background:linear-gradient(135deg,#1e2240 0%,#151830 100%);
              padding:36px 40px 32px; text-align:center; border-bottom:1px solid #2A2D3E;">
              <table cellpadding="0" cellspacing="0" align="center"><tr>
                <td style="padding-right:12px; vertical-align:middle;">
                  <div style="width:44px;height:44px;background:#5F6DF0;border-radius:12px;
                    font-size:22px;line-height:44px;text-align:center;">&#9729;</div>
                </td>
                <td style="vertical-align:middle;">
                  <span style="font-size:22px;font-weight:700;color:#E8EAF6;">CloudVault</span>
                </td>
              </tr></table>
            </td>
          </tr>

          <!-- Body -->
          <tr>
            <td style="padding:40px 40px 32px;">
              <p style="margin:0 0 8px;font-size:24px;font-weight:700;color:#E8EAF6;">Verify your email &#128272;</p>
              <p style="margin:0 0 28px;font-size:15px;color:#8A8FA8;line-height:1.6;">
                Hey <strong style="color:#B0B4CC;">{name}</strong>, thanks for signing up!
                Use the 6-digit code below to confirm your email address.
              </p>

              <!-- OTP digits -->
              <table cellpadding="0" cellspacing="0" align="center" style="margin:0 auto 28px;">
                <tr>{digit_cells}</tr>
              </table>

              <!-- Expiry notice -->
              <table cellpadding="0" cellspacing="0" style="width:100%;background:rgba(95,109,240,0.08);
                border:1px solid rgba(95,109,240,0.2);border-radius:10px;margin-bottom:28px;">
                <tr><td style="padding:14px 18px;">
                  <table cellpadding="0" cellspacing="0"><tr>
                    <td style="padding-right:10px;font-size:18px;vertical-align:middle;">&#9201;</td>
                    <td style="font-size:13px;color:#8A8FA8;vertical-align:middle;">
                      This code expires in <strong style="color:#A78BFA;">10 minutes</strong>.
                    </td>
                  </tr></table>
                </td></tr>
              </table>

              <!-- Security note -->
              <table cellpadding="0" cellspacing="0" style="width:100%;background:rgba(255,91,91,0.05);
                border:1px solid rgba(255,91,91,0.15);border-radius:10px;margin-bottom:28px;">
                <tr><td style="padding:14px 18px;">
                  <table cellpadding="0" cellspacing="0"><tr>
                    <td style="padding-right:10px;font-size:18px;vertical-align:middle;">&#128737;</td>
                    <td style="font-size:13px;color:#8A8FA8;vertical-align:middle;">
                      <strong style="color:#FF9999;">Never share this code</strong> with anyone.
                      CloudVault staff will never ask for your OTP.
                    </td>
                  </tr></table>
                </td></tr>
              </table>

              <p style="margin:0;font-size:13px;color:#4A4D63;text-align:center;">
                Didn&apos;t create an account? You can safely ignore this email.
              </p>
            </td>
          </tr>

          <!-- Footer -->
          <tr>
            <td style="background:#141625;padding:20px 40px;border-top:1px solid #2A2D3E;text-align:center;">
              <p style="margin:0;font-size:12px;color:#4A4D63;">&#169; 2025 CloudVault &middot; Enterprise Cloud Storage</p>
              <p style="margin:6px 0 0;font-size:11px;color:#3A3D53;">This is an automated message. Please do not reply.</p>
            </td>
          </tr>

        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def send_otp_email(to_email: str, name: str, otp: str) -> None:
    """Send an OTP verification email using SMTP settings from environment variables."""
    smtp_host   = os.getenv("SMTP_HOST", "smtp.gmail.com")
    smtp_port   = int(os.getenv("SMTP_PORT", "587"))
    smtp_secure = os.getenv("SMTP_SECURE", "false").lower() == "true"
    smtp_user   = os.getenv("SMTP_USER", "")
    smtp_pass   = os.getenv("SMTP_PASS", "")
    smtp_from   = os.getenv("SMTP_FROM", f"CloudVault <{smtp_user}>")

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"{otp} is your CloudVault verification code"
    msg["From"]    = smtp_from
    msg["To"]      = to_email

    plain = (
        f"Hi {name},\n\n"
        f"Your CloudVault verification code is: {otp}\n\n"
        f"This code expires in 10 minutes.\n\n"
        f"If you didn't request this, please ignore this email."
    )
    msg.attach(MIMEText(plain, "plain"))
    msg.attach(MIMEText(_build_otp_html(name, otp), "html"))

    if smtp_secure:
        server = smtplib.SMTP_SSL(smtp_host, smtp_port)
    else:
        server = smtplib.SMTP(smtp_host, smtp_port)
        server.ehlo()
        server.starttls()
        server.ehlo()

    try:
        if smtp_user and smtp_pass:
            server.login(smtp_user, smtp_pass)
        server.sendmail(smtp_from, [to_email], msg.as_string())
    finally:
        server.quit()
