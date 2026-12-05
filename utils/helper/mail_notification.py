import os
import smtplib
from email.message import EmailMessage
import concurrent.futures
import logging

logger = logging.getLogger(__name__)

class MailNotifier:
    """
    A loosely-coupled, asynchronous email notification module.
    It uses a ThreadPoolExecutor to send emails in the background.
    """
    def __init__(self):
        self.smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
        self.smtp_port = int(os.getenv("SMTP_PORT", 587))
        self.smtp_user = os.getenv("SMTP_USER", "admin.luxor@gmail.com")
        self.smtp_password = os.getenv("SMTP_PASSWORD")
        
        # A thread pool with 2 workers is plenty for background emails
        self.executor = concurrent.futures.ThreadPoolExecutor(max_workers=2)

    def _send_email_sync(self, to_email: str, subject: str, html_content: str):
        """Synchronous method that performs the SMTP communication."""
        if not to_email:
            logger.error("Email not sent: to_email missing.")
            return
            
        if not self.smtp_password:
            logger.warning("SMTP_PASSWORD not configured. Skipping email.")
            return

        try:
            logger.info(f"Starting email dispatch to {to_email} from {self.smtp_user}...")
            
            # 1. Build the Message
            msg = EmailMessage()
            msg['Subject'] = subject
            msg['From'] = self.smtp_user
            msg['To'] = to_email
            msg.set_content("Please enable HTML to view this email.")
            msg.add_alternative(html_content, subtype='html')

            # 3. Connect and Send
            with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
                server.starttls()
                server.login(self.smtp_user, self.smtp_password)
                server.send_message(msg)
                
            logger.info(f"Successfully sent notification email to {to_email}")
        except Exception as e:
            logger.error(f"Failed to send email to {to_email}: {e}")

    def send_notification_async(self, to_email: str, subject: str, html_content: str):
        """
        Public method to trigger the email asynchronously.
        """
        self.executor.submit(self._send_email_sync, to_email, subject, html_content)

# Global instance to be imported and used anywhere
mailer = MailNotifier()

def get_email_template(title: str, message: str, items_html: str, amount_label: str, amount: str, transaction_id: str, currency_symbol: str = "£") -> str:
    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <meta charset="UTF-8">
    </head>
    <body style="font-family: 'Inter', 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #f4f7f6; margin: 0; padding: 20px 0;">
      <table width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color: #f4f7f6;">
        <tr>
          <td align="center">
            <table width="600" cellpadding="0" cellspacing="0" border="0" style="background-color: #ffffff; border-radius: 12px; overflow: hidden; box-shadow: 0 4px 15px rgba(0,0,0,0.05); margin: 0 auto;">
              <tr>
                <td align="center" style="background-color: #D32F2F; padding: 40px 20px;">
                  <table cellpadding="0" cellspacing="0" border="0">
                    <tr>
                      <td align="center" style="background-color: #ffffff; width: 60px; height: 60px; border-radius: 12px; background: linear-gradient(135deg, #D32F2F, #FF8A65);">
                        <span style="color: #ffffff; font-size: 36px; font-weight: bold; line-height: 60px; font-family: serif;">L</span>
                      </td>
                    </tr>
                  </table>
                  <h1 style="color: #ffffff; font-size: 24px; font-weight: 600; margin: 20px 0 0 0; letter-spacing: 0.5px;">Luxor (Fashion and lifestyle)</h1>
                </td>
              </tr>
              <tr>
                <td style="padding: 40px 40px 20px 40px;">
                  <h2 style="color: #1a1a1a; font-size: 22px; font-weight: 600; margin: 0 0 15px 0;">{title}</h2>
                  <p style="color: #4a5568; font-size: 16px; line-height: 1.6; margin: 0 0 30px 0;">{message}</p>
                  
                  <table width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color: #f8fafc; border-radius: 8px; border: 1px solid #e2e8f0;">
                    <tr>
                      <td style="padding: 20px;">
                        <table width="100%" cellpadding="0" cellspacing="0" border="0">
                          <tr>
                            <td valign="top" style="color: #718096; font-size: 14px; font-weight: 500; padding-bottom: 15px; width: 30%;">Items</td>
                            <td align="right" valign="top" style="color: #1a1a1a; font-size: 15px; padding-bottom: 15px;">
                              {items_html}
                            </td>
                          </tr>
                          <tr>
                            <td valign="top" style="color: #718096; font-size: 14px; font-weight: 500; padding-bottom: 15px; border-top: 1px solid #e2e8f0; padding-top: 15px;">Transaction ID</td>
                            <td align="right" valign="top" style="color: #D32F2F; font-size: 14px; font-family: monospace; font-weight: 600; padding-bottom: 15px; border-top: 1px solid #e2e8f0; padding-top: 15px;">
                              {transaction_id}
                            </td>
                          </tr>
                          <tr>
                            <td valign="top" style="color: #718096; font-size: 14px; font-weight: 500; padding-bottom: 5px; border-top: 1px solid #e2e8f0; padding-top: 15px;">{amount_label}</td>
                            <td align="right" valign="top" style="color: #D32F2F; font-size: 18px; font-weight: 700; padding-bottom: 5px; border-top: 1px solid #e2e8f0; padding-top: 15px;">
                              {currency_symbol}{amount}
                            </td>
                          </tr>
                        </table>
                      </td>
                    </tr>
                  </table>
                  
                  <div style="text-align: center; margin-top: 35px;">
                    <p style="color: #4a5568; font-size: 16px; font-weight: 500; margin: 0;">Thank You For shopping!</p>
                  </div>
                </td>
              </tr>
              <tr>
                <td align="center" style="padding: 20px 40px 30px 40px; background-color: #ffffff;">
                  <table width="100%" cellpadding="0" cellspacing="0" border="0">
                    <tr>
                      <td style="border-top: 1px solid #edf2f7; padding-top: 20px; text-align: center;">
                        <p style="color: #a0aec0; font-size: 12px; line-height: 1.5; margin: 0;">
                          This is an automated notification from the Luxor Agentic Ecosystem.
                        </p>
                      </td>
                    </tr>
                  </table>
                </td>
              </tr>
            </table>
          </td>
        </tr>
      </table>
    </body>
    </html>
    """
    return html