import sys
import os
from PyQt6.QtWidgets import QApplication, QWidget, QVBoxLayout, QLabel, QPushButton, QTextEdit, QLineEdit, QComboBox, QCheckBox, QMessageBox
from PyQt6.QtGui import QIcon, QFont
from PyQt6.QtCore import Qt, QTimer
import time
import json
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
import threading
import logging
import os
import re
from datetime import datetime
import subprocess

# ---------------------------
# CONFIGURATION
# ---------------------------
DEFAULT_SENDER_EMAIL = os.environ.get("WATCHDOG_SMTP_SENDER", "")
DEFAULT_OUTLOOK_APP_PASSWORD = os.environ.get("WATCHDOG_SMTP_PASSWORD", "")

DEFAULT_RECIPIENT_EMAILS = [
    "warwick.bartrum@columbiassusex.com",
    "warwick.andrew.bartrum@gmail.com",
    "shannonbarber1218@gmail.com",
    "warwick.bartrum@outlook.com"
]

DEFAULT_RECIPIENT_TEXTS = [
    "9044298301@txt.att.net",
    "9044363401@txt.att.net"
]

# ---------------------------
# LOGGING
# ---------------------------
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ---------------------------
# SMTP HELPER
# ---------------------------
def send_email(subject, body, sender_email, recipient_emails, outlook_app_password):
    # Configure SMTP connection for Gmail/Outlook
    smtp_server = "smtp.gmail.com"
    port = 587
    credentials = smtplib.SMTP(smtp_server, port)
    credentials.starttls()  # Use TLS encryption
    credentials.login(sender_email, outlook_app_password)
    
    # Construct email message
    msg = MIMEMultipart()
    msg["From"] = sender_email
    msg["To"] = recipient_emails[0] if len(recipient_emails) > 0 else ""
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain"))

    # Send email
    try:
        credentials.sendmail(sender_email, recipient_emails, msg.as_string())
        credentials.quit()
        logger.info("Email successfully sent to %s", recipient_emails)
        return True
    except Exception as e:
        logger.error("Failed to send email. Error: %s", str(e))
        return False

# ---------------------------
# FILE MONITORING
# ---------------------------
class FileWatcher:
    def __init__(self, paths_to_monitor):
        self.paths_to_monitor = paths_to_monitor
        self.file_changes = []

    def start_monitoring(self):
        logger.info("Starting file monitoring...")

        # Initialize watchdog observer
        from watchdog.observers import Observer
        from watchdog.events import FileSystemEventHandler

        class FileChangeHandler(FileSystemEventHandler):
            def on_created(self, event):
                if event.is_directory:
                    return
                self.on_file_change(event)

            def on_modified(self, event):
                if event.is_directory:
                    return
                self.on_file_change(event)

            def on_deleted(self, event):
                if event.is_directory:
                    return
                self.on_file_change(event)

            def on_file_change(self, event):
                if not event.src_path.startswith(tuple(self.paths_to_monitor)):
                    return
                timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                self.file_changes.append({
                    "timestamp": timestamp,
                    "filename": os.path.basename(event.src_path),
                    "action": "CREATED" if event.event_type == "created" else "MODIFIED" if event.event_type == "modified" else "DELETED",
                    "full_path": event.src_path
                })
                logger.info("File change detected: %s (%s)", event.src_path, event.event_type)

        # Start observer for each monitored path
        observer = Observer()
        for path in self.paths_to_monitor:
            observer.schedule(FileChangeHandler(), path, recursive=True)

        observer.start()
        logger.info("File monitoring started successfully.")

        # Periodic check for file changes
        def check_changes():
            while True:
                time.sleep(1)
                if self.file_changes:
                    logger.info("File change detected: %s", self.file_changes[-1])
                    self.send_notification(self.file_changes[-1])
                    self.file_changes.pop()

        # Start background thread to check for file changes
        thread = threading.Thread(target=check_changes)
        thread.daemon = True
        thread.start()
        return observer

    def send_notification(self, change):
        # Get the latest change
        if not change:
            return

        # Prepare notification message
        message = f"""
File Change Detected at {change['timestamp']}

Action: {change['action']}
Filename: {change['filename']}
Full Path: {change['full_path']}

---

This is a real-time notification from the Watchdog App.
"""
        # Send email notification
        if send_email(
            subject=f"File Change Alert: {change['filename']}",
            body=message,
            sender_email=DEFAULT_SENDER_EMAIL,
            recipient_emails=DEFAULT_RECIPIENT_EMAILS,
            outlook_app_password=DEFAULT_OUTLOOK_APP_PASSWORD
        ):
            logger.info("Notification sent via email.")
        else:
            logger.error("Failed to send email notification.")

# ---------------------------
# MAIN APPLICATION WINDOW
# ---------------------------
class WatchdogApp(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Watchdog File Monitor")
        self.resize(800, 600)
        self.initUI()
        self.file_watcher = None
        self.monitoring = False

    def initUI(self):
        layout = QVBoxLayout()

        # Title Label
        title_label = QLabel("Watchdog File Monitor")
        title_label.setFont(QFont("Arial", 24, QFont.Bold))
        layout.addWidget(title_label)

        # Recipient Emails Text Edit
        self.recipient_text_edit = QTextEdit()
        self.recipient_text_edit.setPlaceholderText("Enter recipient email(s) (comma separated)")
        self.recipient_text_edit.setFixedHeight(50)
        layout.addWidget(self.recipient_text_edit)

        # Paths to Monitor
        self.paths_text_edit = QTextEdit()
        self.paths_text_edit.setPlaceholderText("Enter path(s) to monitor (comma separated)")
        self.paths_text_edit.setFixedHeight(50)
        layout.addWidget(self.paths_text_edit)

        # Enable Monitoring Checkbox
        self.monitor_checkbox = QCheckBox("Enable File Monitoring")
        layout.addWidget(self.monitor_checkbox)

        # Start Monitoring Button
        self.start_button = QPushButton("Start Monitoring")
        self.start_button.clicked.connect(self.start_monitoring)
        layout.addWidget(self.start_button)

        # Status Label
        self.status_label = QLabel("Status: Idle")
        self.status_label.setStyleSheet("color: green;")
        layout.addWidget(self.status_label)

        self.setLayout(layout)

    def start_monitoring(self):
        if not self.monitor_checkbox.isChecked():
            QMessageBox.warning(self, "Warning", "Please enable file monitoring before starting.")
            return

        # Parse paths and recipients
        try:
            paths = [p.strip() for p in self.paths_text_edit.toPlainText().split(",") if p.strip()]
            recipients = [r.strip() for r in self.recipient_text_edit.toPlainText().split(",") if r.strip()]
            if not paths:
                QMessageBox.warning(self, "Warning", "Please enter at least one path to monitor.")
                return
            if not recipients:
                QMessageBox.warning(self, "Warning", "Please enter at least one recipient email.")
                return

            # Initialize FileWatcher
            self.file_watcher = FileWatcher(paths)
            self.monitoring = True
            self.status_label.setText("Status: Monitoring active")

            # Start monitoring
            self.file_watcher.start_monitoring()

        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to start monitoring: {str(e)}")

# ---------------------------
# RUN APPLICATION
# ---------------------------
def main():
    app = QApplication(sys.argv)
    window = WatchdogApp()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
