"""
Gmail Watcher Script for AI Employee Vault
Monitors Gmail inbox for important unread emails and creates action items.

Implementation with:
- Google Gmail API integration
- OAuth2 authentication via credentials.json
- Priority classification (High, Medium, Low)
- Action item creation in Needs_Action folder
- Comprehensive logging
- Configurable check interval (default: 120 seconds)
"""

import os
import re
import time
import threading
import base64
from datetime import datetime
from pathlib import Path
from email.utils import parsedate_to_datetime
from typing import Optional, Dict, List, Tuple

try:
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
except ImportError:
    print("[WARNING] Google API libraries not installed. Run: pip install --upgrade google-api-python-client google-auth-httplib2 google-auth-oauthlib")
    raise


# Configuration
VAULT_ROOT = Path(__file__).parent.resolve()
NEEDS_ACTION_FOLDER = VAULT_ROOT / "Needs_Action"
LOGS_FOLDER = VAULT_ROOT / "Logs"
CREDENTIALS_FILE = VAULT_ROOT / "credentials.json"
TOKEN_FILE = VAULT_ROOT / "token.json"  # Stores OAuth2 token

# Gmail API Scopes
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]

# Check interval in seconds
CHECK_INTERVAL = 120

# Priority Keywords
HIGH_PRIORITY_KEYWORDS = [
    r'urgent', r'asap', r'critical', r'emergency', r'priority',
    r'important', r'action required', r'immediate', r'deadline',
    r'overdue', r'escalat', r'alert', r'warning', r'error'
]

MEDIUM_PRIORITY_KEYWORDS = [
    r'review', r'approval', r'request', r'follow.?up',
    r'question', r'update', r'status', r'reminder',
    r'schedule', r'meeting', r'call', r'interview'
]


class ActionLogger:
    """
    Thread-safe logger that writes action logs to a file.
    """

    def __init__(self, log_folder: Path):
        self._log_folder = log_folder
        self._lock = threading.Lock()
        log_folder.mkdir(exist_ok=True)

    def log(self, action: str, email_id: str, subject: str, details: str = ""):
        """Log an action to the daily log file."""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_file = self._log_folder / f"gmail_watcher_{datetime.now().strftime('%Y-%m-%d')}.log"
        
        log_entry = f"[{timestamp}] [{action}] [{email_id[:8]}] {subject}"
        if details:
            log_entry += f" - {details}"
        log_entry += "\n"

        with self._lock:
            with open(log_file, "a", encoding="utf-8") as f:
                f.write(log_entry)


class BaseWatcher:
    """
    Base class for watcher implementations.
    Provides common functionality for monitoring and processing.
    """

    def __init__(self, check_interval: int = 120):
        self._check_interval = check_interval
        self._running = False
        self._logger = ActionLogger(LOGS_FOLDER)
        self._processed_ids = set()
        self._lock = threading.Lock()

    def is_processed(self, item_id: str) -> bool:
        """Check if item has already been processed."""
        with self._lock:
            return item_id in self._processed_ids

    def mark_processed(self, item_id: str):
        """Mark item as processed."""
        with self._lock:
            self._processed_ids.add(item_id)

    def start(self):
        """Start the watcher loop."""
        self._running = True
        self._run_loop()

    def stop(self):
        """Stop the watcher loop."""
        self._running = False

    def _run_loop(self):
        """Main watcher loop - to be implemented by subclasses."""
        raise NotImplementedError("Subclasses must implement _run_loop")


class GmailWatcher(BaseWatcher):
    """
    Gmail Watcher - Monitors Gmail inbox for important unread emails.
    
    Features:
    - OAuth2 authentication with Google API
    - Fetches unread emails from inbox
    - Classifies priority based on subject/sender/content
    - Creates .md action items in Needs_Action folder
    - Tracks processed emails to avoid duplicates
    """

    def __init__(self, check_interval: int = CHECK_INTERVAL):
        super().__init__(check_interval)
        self._creds = None
        self._service = None
        self._priority_patterns = self._compile_priority_patterns()

    def _compile_priority_patterns(self) -> Dict[str, List]:
        """Pre-compile regex patterns for priority classification."""
        return {
            'high': [re.compile(p, re.IGNORECASE) for p in HIGH_PRIORITY_KEYWORDS],
            'medium': [re.compile(p, re.IGNORECASE) for p in MEDIUM_PRIORITY_KEYWORDS]
        }

    def authenticate(self) -> bool:
        """
        Authenticate with Google API using OAuth2.
        
        Returns:
            bool: True if authentication successful, False otherwise
        """
        if not CREDENTIALS_FILE.exists():
            print(f"[ERROR] Credentials file not found: {CREDENTIALS_FILE}")
            print("[INFO] Please download credentials.json from Google Cloud Console")
            return False

        try:
            # Load existing token or create new credentials
            if TOKEN_FILE.exists():
                self._creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)

            # Refresh or request new credentials
            if not self._creds or not self._creds.valid:
                if self._creds and self._creds.expired and self._creds.refresh_token:
                    self._creds.refresh(Request())
                else:
                    flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, SCOPES)
                    self._creds = flow.run_local_server(port=0)

                # Save credentials for next run
                with open(TOKEN_FILE, "w", encoding="utf-8") as token:
                    token.write(self._creds.to_json())

            # Build Gmail API service
            self._service = build("gmail", "v1", credentials=self._creds)
            print("[INFO] Gmail API authentication successful")
            return True

        except Exception as e:
            print(f"[ERROR] Authentication failed: {e}")
            return False

    def _classify_priority(self, subject: str, sender: str, snippet: str) -> str:
        """
        Classify email priority based on content.
        
        Args:
            subject: Email subject line
            sender: Email sender address
            snippet: Email snippet/preview
            
        Returns:
            str: Priority level ('High', 'Medium', 'Low')
        """
        # Combine text for analysis
        text = f"{subject} {snippet}".lower()
        sender_lower = sender.lower()

        # Check for high priority patterns
        for pattern in self._priority_patterns['high']:
            if pattern.search(text):
                return 'High'

        # Check for medium priority patterns
        for pattern in self._priority_patterns['medium']:
            if pattern.search(text):
                return 'Medium'

        # Check if sender is from important domains
        important_domains = ['@company.com', '@client.com', '@partner.com', '@executive']
        for domain in important_domains:
            if domain in sender_lower:
                return 'Medium'

        return 'Low'

    def _fetch_unread_emails(self, max_results: int = 10) -> List[Dict]:
        """
        Fetch unread emails from Gmail inbox.
        
        Args:
            max_results: Maximum number of emails to fetch
            
        Returns:
            List of email dictionaries with id, subject, sender, snippet, date
        """
        emails = []

        try:
            # Fetch unread messages from inbox
            results = self._service.users().messages().list(
                userId="me",
                q="is:unread",
                maxResults=max_results
            ).execute()

            messages = results.get("messages", [])

            for msg in messages:
                msg_detail = self._service.users().messages().get(
                    userId="me",
                    id=msg["id"],
                    format="metadata",
                    metadataHeaders=["From", "To", "Subject", "Date"]
                ).execute()

                # Extract metadata
                headers = msg_detail.get("payload", {}).get("headers", [])
                email_data = {
                    "id": msg["id"],
                    "subject": "",
                    "sender": "",
                    "date": "",
                    "snippet": msg_detail.get("snippet", "")
                }

                for header in headers:
                    name = header.get("name", "").lower()
                    value = header.get("value", "")
                    if name == "subject":
                        email_data["subject"] = value
                    elif name == "from":
                        email_data["sender"] = value
                    elif name == "date":
                        email_data["date"] = value

                emails.append(email_data)

        except HttpError as error:
            print(f"[ERROR] Gmail API error: {error}")
            self._logger.log("API_ERROR", "N/A", f"Gmail API error: {error}")

        return emails

    def _create_action_item(self, email: Dict, priority: str) -> Path:
        """
        Create .md action item for an email.
        
        Args:
            email: Email data dictionary
            priority: Classified priority level
            
        Returns:
            Path to created action item file
        """
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        subject_safe = re.sub(r'[^\w\s-]', '', email["subject"])[:50]
        
        # Create action file with timestamped name
        action_filename = f"{timestamp}_email_{subject_safe}.md"
        action_path = NEEDS_ACTION_FOLDER / action_filename

        # Parse date if available
        try:
            email_date = parsedate_to_datetime(email["date"])
            date_str = email_date.strftime("%Y-%m-%d %H:%M:%S")
        except (ValueError, TypeError):
            date_str = email["date"] or "Unknown"

        # Extract sender name and email
        sender_match = re.match(r'(.+?)?\s*<(.+?)>', email["sender"])
        if sender_match:
            sender_name = sender_match.group(1) or "Unknown"
            sender_email = sender_match.group(2)
        else:
            sender_name = email["sender"]
            sender_email = email["sender"]

        # Priority-specific action items
        priority_actions = self._get_priority_actions(priority)

        action_content = f"""# Email Action Required

## Priority: {priority}
- **From:** {sender_name} ({sender_email})
- **Subject:** {email["subject"]}
- **Received:** {date_str}
- **Gmail ID:** {email["id"]}

## Email Preview
{email["snippet"][:500]}{'...' if len(email["snippet"]) > 500 else ''}

## Actions Required
{priority_actions}

## Response Draft
_**To:** {sender_email}_  
_**Subject:** Re: {email["subject"]}_

_Draft your response here..._

## Notes
_Add any relevant notes or context here._

---
*Auto-generated by Gmail Watcher*  
*Check interval: {CHECK_INTERVAL} seconds*
"""

        with open(action_path, "w", encoding="utf-8") as f:
            f.write(action_content)

        return action_path

    def _get_priority_actions(self, priority: str) -> str:
        """Get priority-specific action checkboxes."""
        actions = {
            'High': """- [ ] **URGENT** - Respond immediately
- [ ] Assess impact and urgency
- [ ] Take required action or escalate
- [ ] Mark email as read after handling""",

            'Medium': """- [ ] Review email content carefully
- [ ] Determine if action is needed
- [ ] Respond within 24 hours
- [ ] Delegate if appropriate
- [ ] Mark email as read after handling""",

            'Low': """- [ ] Review when convenient
- [ ] File or archive if no action needed
- [ ] Respond within 48 hours if needed
- [ ] Mark email as read after handling"""
        }
        return actions.get(priority, "- [ ] Review and process email")

    def _run_loop(self):
        """Main Gmail watcher loop."""
        print(f"[INFO] Gmail Watcher started (Check interval: {CHECK_INTERVAL}s)")
        print(f"[INFO] Monitoring Gmail inbox for unread emails")
        print(f"[INFO] Action items created in: {NEEDS_ACTION_FOLDER}")
        print(f"[INFO] Logs saved to: {LOGS_FOLDER}")
        print("")

        while self._running:
            try:
                # Fetch unread emails
                emails = self._fetch_unread_emails(max_results=10)

                if not emails:
                    print(f"[INFO] [{datetime.now().strftime('%H:%M:%S')}] No new unread emails")
                else:
                    for email in emails:
                        # Skip if already processed
                        if self.is_processed(email["id"]):
                            continue

                        # Classify priority
                        priority = self._classify_priority(
                            email["subject"],
                            email["sender"],
                            email["snippet"]
                        )

                        # Create action item
                        action_path = self._create_action_item(email, priority)

                        # Log the action
                        self._logger.log(
                            "EMAIL_PROCESSED",
                            email["id"],
                            email["subject"],
                            f"Priority: {priority} | From: {email['sender']}"
                        )

                        # Mark as processed
                        self.mark_processed(email["id"])

                        print(f"[SUCCESS] [{priority}] {email['subject'][:50]} -> {action_path.name}")

                # Wait for next check
                for _ in range(CHECK_INTERVAL):
                    if not self._running:
                        break
                    time.sleep(1)

            except Exception as e:
                print(f"[ERROR] Gmail Watcher error: {e}")
                self._logger.log("ERROR", "N/A", f"Watcher error: {e}")
                time.sleep(10)  # Brief pause before retry

        print("\n[INFO] Gmail Watcher stopped")


def ensure_folders_exist():
    """Ensure required folders exist."""
    NEEDS_ACTION_FOLDER.mkdir(exist_ok=True)
    LOGS_FOLDER.mkdir(exist_ok=True)


def main():
    """Start the Gmail watcher."""
    ensure_folders_exist()

    # Check for credentials file
    if not CREDENTIALS_FILE.exists():
        print(f"[ERROR] Missing credentials.json file!")
        print(f"[INFO] Please follow these steps:")
        print(f"  1. Go to Google Cloud Console (https://console.cloud.google.com)")
        print(f"  2. Create a new project or select existing one")
        print(f"  3. Enable Gmail API")
        print(f"  4. Create OAuth2 credentials (Desktop app)")
        print(f"  5. Download credentials.json to: {CREDENTIALS_FILE}")
        return

    watcher = GmailWatcher(check_interval=CHECK_INTERVAL)

    # Authenticate
    if not watcher.authenticate():
        print("[ERROR] Failed to authenticate. Exiting.")
        return

    try:
        watcher.start()
    except KeyboardInterrupt:
        watcher.stop()


if __name__ == "__main__":
    main()
