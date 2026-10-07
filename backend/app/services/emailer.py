import logging
import smtplib
from email.message import EmailMessage
from email.utils import parseaddr
from pathlib import Path

from ..config import get_settings

log = logging.getLogger(__name__)


def smtp_configured() -> bool:
    return bool(get_settings().smtp_host)


def send_email(to: str, subject: str, html: str | None, text: str, attachments: list[Path] | None = None,
               bcc_self: bool = False) -> None:
    s = get_settings()
    if not s.smtp_host:
        log.info("[email disabled] to=%s subject=%s attachments=%s\n%s", to, subject, attachments, text)
        return
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.smtp_from, to, subject
    msg["Reply-To"] = s.smtp_from
    if bcc_self:
        msg["Bcc"] = parseaddr(s.smtp_from)[1]
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    for path in attachments or []:
        msg.add_attachment(path.read_bytes(), maintype="application", subtype="pdf", filename=path.name)
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=30) as smtp:
        smtp.starttls()
        if s.smtp_user:
            smtp.login(s.smtp_user, s.smtp_password)
        smtp.send_message(msg)
