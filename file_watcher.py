"""
File Watcher Script for AI Employee Vault - Silver Tier
Monitors Inbox folder and processes new files into the vault.

Silver Tier implementation with:
- MD5 hash-based deduplication (in-memory only)
- Automatic classification and routing to categorized folders
- Intelligent rules based on filename and content analysis
- on_created events only (ignores on_modified, on_moved)
- Robust error handling for locked/incomplete files
- Comprehensive logging of all actions
"""

import os
import re
import shutil
import time
import hashlib
import threading
from datetime import datetime
from pathlib import Path
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler


# Configuration
VAULT_ROOT = Path(__file__).parent.resolve()
INBOX_FOLDER = VAULT_ROOT / "Inbox"
NEEDS_ACTION_FOLDER = VAULT_ROOT / "Needs_Action"

# Silver Tier Classification Folders
PLAN_FOLDER = VAULT_ROOT / "Plan"
SKILLS_FOLDER = VAULT_ROOT / "Skills"
PENDING_APPROVAL_FOLDER = VAULT_ROOT / "Pending_Approval"
DONE_FOLDER = VAULT_ROOT / "Done"
LOGS_FOLDER = VAULT_ROOT / "Logs"

# Classification Categories
CATEGORY_PLAN = "Plan"
CATEGORY_SKILLS = "Skills"
CATEGORY_PENDING_APPROVAL = "Pending_Approval"
CATEGORY_DONE = "Done"
CATEGORY_NEEDS_ACTION = "Needs_Action"  # Default for unclassified files


class HashCache:
    """
    Thread-safe in-memory cache for MD5 hashes of processed files.
    Uses a simple set() - no disk I/O, cleared on script restart.
    """

    def __init__(self):
        self._hashes = set()
        self._lock = threading.Lock()

    def contains(self, file_hash: str) -> bool:
        """Check if hash exists in cache."""
        with self._lock:
            return file_hash in self._hashes

    def add(self, file_hash: str):
        """Add hash to cache."""
        with self._lock:
            self._hashes.add(file_hash)


class ActionLogger:
    """
    Thread-safe logger that writes action logs to a file.
    """

    def __init__(self, log_folder: Path):
        self._log_folder = log_folder
        self._lock = threading.Lock()
        log_folder.mkdir(exist_ok=True)

    def log(self, action: str, filename: str, category: str, details: str = ""):
        """Log an action to the daily log file."""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_file = self._log_folder / f"file_watcher_{datetime.now().strftime('%Y-%m-%d')}.log"
        
        log_entry = f"[{timestamp}] [{action}] [{category}] {filename}"
        if details:
            log_entry += f" - {details}"
        log_entry += "\n"

        with self._lock:
            with open(log_file, "a", encoding="utf-8") as f:
                f.write(log_entry)


class FileClassifier:
    """
    Silver Tier: Intelligent file classifier based on filename and content patterns.
    
    Classification Rules:
    - Plan: Contains planning, strategy, roadmap, timeline, proposal keywords
    - Skills: Training, certification, course, tutorial, learning materials
    - Pending_Approval: Invoice, payment, contract, agreement, approval keywords
    - Done: Completed, finished, final, report keywords
    - Needs_Action: Default for unclassified files
    """

    # Keyword patterns for each category (case-insensitive)
    PLAN_KEYWORDS = [
        r'plan', r'strategy', r'roadmap', r'timeline', r'proposal',
        r'objective', r'goal', r'initiative', r'project.*plan',
        r'quarterly', r'annual.*plan', r'budget.*plan', r'work.*plan'
    ]

    SKILLS_KEYWORDS = [
        r'training', r'course', r'certification', r'tutorial',
        r'learning', r'workshop', r'seminar', r'webinar',
        r'education', r'credential', r'license', r'skill',
        r'curriculum', r'syllabus', r'lesson', r'module'
    ]

    PENDING_APPROVAL_KEYWORDS = [
        r'invoice', r'payment', r'contract', r'agreement',
        r'approval', r'authorize', r'purchase.*order', r'po[-_]',
        r'receipt', r'quote', r'estimate', r'bid', r'tender',
        r'expense', r'reimbursement', r'budget.*request'
    ]

    DONE_KEYWORDS = [
        r'completed', r'finished', r'final', r'report',
        r'summary', r'recap', r'concluded', r'closed',
        r'resolved', r'delivered', r'submitted', r'archived'
    ]

    def __init__(self):
        self._compile_patterns()

    def _compile_patterns(self):
        """Pre-compile regex patterns for efficiency."""
        self._plan_patterns = [re.compile(p, re.IGNORECASE) for p in self.PLAN_KEYWORDS]
        self._skills_patterns = [re.compile(p, re.IGNORECASE) for p in self.SKILLS_KEYWORDS]
        self._approval_patterns = [re.compile(p, re.IGNORECASE) for p in self.PENDING_APPROVAL_KEYWORDS]
        self._done_patterns = [re.compile(p, re.IGNORECASE) for p in self.DONE_KEYWORDS]

    def classify(self, file_path: Path) -> tuple[str, str]:
        """
        Classify a file based on filename and content.
        
        Returns:
            tuple: (category, reason) - classification category and reason for classification
        """
        filename = file_path.name
        stem = file_path.stem

        # First, check filename patterns (faster, no file I/O)
        category, reason = self._classify_by_filename(filename, stem)
        if category:
            return category, reason

        # If filename doesn't match, try content analysis for text-based files
        category, reason = self._classify_by_content(file_path)
        if category:
            return category, reason

        # Default to Needs_Action
        return CATEGORY_NEEDS_ACTION, "No matching classification rules"

    def _classify_by_filename(self, filename: str, stem: str) -> tuple[str | None, str | None]:
        """Classify based on filename patterns."""
        # Check each category's patterns
        for pattern in self._plan_patterns:
            if pattern.search(filename):
                return CATEGORY_PLAN, f"Filename matches plan pattern: {pattern.pattern}"

        for pattern in self._skills_patterns:
            if pattern.search(filename):
                return CATEGORY_SKILLS, f"Filename matches skills pattern: {pattern.pattern}"

        for pattern in self._approval_patterns:
            if pattern.search(filename):
                return CATEGORY_PENDING_APPROVAL, f"Filename matches approval pattern: {pattern.pattern}"

        for pattern in self._done_patterns:
            if pattern.search(filename):
                return CATEGORY_DONE, f"Filename matches done pattern: {pattern.pattern}"

        return None, None

    def _classify_by_content(self, file_path: Path) -> tuple[str | None, str | None]:
        """
        Classify based on file content (for text-based files only).
        
        Only analyzes files with text-based extensions to avoid binary file issues.
        """
        text_extensions = {'.txt', '.md', '.rst', '.csv', '.json', '.xml', '.yaml', '.yml', '.log'}
        
        if file_path.suffix.lower() not in text_extensions:
            return None, None

        try:
            # Read first 8KB of file for content analysis
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read(8192).lower()
        except (OSError, IOError, PermissionError):
            return None, None

        # Check content against each category
        for pattern in self._plan_patterns:
            if pattern.search(content):
                return CATEGORY_PLAN, f"Content matches plan pattern: {pattern.pattern}"

        for pattern in self._skills_patterns:
            if pattern.search(content):
                return CATEGORY_SKILLS, f"Content matches skills pattern: {pattern.pattern}"

        for pattern in self._approval_patterns:
            if pattern.search(content):
                return CATEGORY_PENDING_APPROVAL, f"Content matches approval pattern: {pattern.pattern}"

        for pattern in self._done_patterns:
            if pattern.search(content):
                return CATEGORY_DONE, f"Content matches done pattern: {pattern.pattern}"

        return None, None


def calculate_md5(file_path: Path) -> str:
    """
    Calculate MD5 hash of a file.
    
    Raises:
        OSError: If file is locked or inaccessible (still being written)
        IOError: If file cannot be read
    """
    hash_md5 = hashlib.md5()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            hash_md5.update(chunk)
    return hash_md5.hexdigest()


class FileDropHandler(FileSystemEventHandler):
    """
    Handle file drop events in Inbox folder.

    Silver Tier: Automatically classifies and routes files to appropriate folders.
    Only responds to 'on_created' events.
    Ignores 'on_modified' and 'on_moved' to prevent OS metadata re-triggers.
    """

    def __init__(self):
        self._hash_cache = HashCache()
        self._processing_lock = threading.Lock()
        self._classifier = FileClassifier()
        self._logger = ActionLogger(LOGS_FOLDER)

    def on_created(self, event):
        """
        Process newly created files in Inbox.

        Explicitly ignores:
        - Directory events
        - Hidden/temporary files
        - Files already in hash cache (deduplication)
        - Files that are locked/incomplete
        """
        # Ignore directories
        if event.is_directory:
            return

        file_path = Path(event.src_path)

        # Skip hidden files and temporary files
        if file_path.name.startswith("~") or file_path.suffix.lower() == ".tmp":
            return

        # Skip if file doesn't exist (race condition handling)
        if not file_path.exists():
            return

        # Use lock to prevent concurrent processing of same file
        with self._processing_lock:
            # Calculate MD5 hash for deduplication
            try:
                file_hash = calculate_md5(file_path)
            except (OSError, IOError, PermissionError) as e:
                # File is locked or still being written - skip silently
                # The OS will trigger another on_created when file is ready
                print(f"[SKIP] File locked/incomplete: {file_path.name} ({type(e).__name__})")
                return

            # Check hash cache - ABORT if duplicate
            if self._hash_cache.contains(file_hash):
                print(f"[SKIP] Duplicate (hash exists): {file_path.name}")
                self._logger.log("SKIP_DUPLICATE", file_path.name, "N/A", "MD5 hash already processed")
                return

            # Wait briefly to ensure file is fully written
            time.sleep(0.3)

            # Re-verify file still exists after wait
            if not file_path.exists():
                print(f"[SKIP] File no longer exists: {file_path.name}")
                return

            # Re-calculate hash after wait (file may have changed)
            try:
                file_hash = calculate_md5(file_path)
            except (OSError, IOError, PermissionError):
                print(f"[SKIP] File locked on re-check: {file_path.name}")
                return

            # Final duplicate check with updated hash
            if self._hash_cache.contains(file_hash):
                print(f"[SKIP] Duplicate (hash exists): {file_path.name}")
                self._logger.log("SKIP_DUPLICATE", file_path.name, "N/A", "MD5 hash already processed (re-check)")
                return

            try:
                # Silver Tier: Classify and route file
                category, reason = self._classifier.classify(file_path)
                
                # Process file based on classification
                self._process_file(file_path, file_hash, category, reason)
                
                # Add to cache only after successful processing
                self._hash_cache.add(file_hash)
            except Exception as e:
                print(f"[ERROR] Failed to process {file_path.name}: {e}")
                self._logger.log("ERROR", file_path.name, "N/A", str(e))

    def _process_file(self, file_path: Path, file_hash: str, category: str, reason: str):
        """
        Process file based on its classification.
        
        Silver Tier: Copies file to appropriate folder and creates action item.
        """
        # Get destination folder based on category
        dest_folder = self._get_category_folder(category)
        
        # Copy file to destination folder
        dest_path = dest_folder / file_path.name
        
        # Handle filename conflicts
        if dest_path.exists():
            dest_path = self._generate_unique_path(dest_folder, file_path)
        
        # Copy file (preserving original in Inbox)
        shutil.copy2(file_path, dest_path)
        
        # Create action item in Needs_Action for tracking
        self._create_action_item(file_path, dest_path, category, reason)
        
        # Log the action
        self._logger.log(
            "CLASSIFIED", 
            file_path.name, 
            category, 
            f"Hash: {file_hash[:8]}... | {reason} | Copied to: {dest_path.name}"
        )
        
        print(f"[SUCCESS] [{category}] {file_path.name} -> {dest_folder.name}/")

    def _get_category_folder(self, category: str) -> Path:
        """Get the destination folder for a category."""
        folder_map = {
            CATEGORY_PLAN: PLAN_FOLDER,
            CATEGORY_SKILLS: SKILLS_FOLDER,
            CATEGORY_PENDING_APPROVAL: PENDING_APPROVAL_FOLDER,
            CATEGORY_DONE: DONE_FOLDER,
        }
        return folder_map.get(category, NEEDS_ACTION_FOLDER)

    def _generate_unique_path(self, folder: Path, file_path: Path) -> Path:
        """Generate a unique filename if destination already exists."""
        stem = file_path.stem
        suffix = file_path.suffix
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        new_name = f"{stem}_{timestamp}{suffix}"
        return folder / new_name

    def _create_action_item(self, file_path: Path, dest_path: Path, category: str, reason: str):
        """
        Create .md action item in Needs_Action folder.

        The .md file links to both the original file and the copied file.
        """
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        stem = file_path.stem
        suffix = file_path.suffix

        # Create action file with timestamped name
        action_filename = f"{timestamp}_{stem}.md"
        action_path = NEEDS_ACTION_FOLDER / action_filename

        # Get file size (handle potential errors)
        try:
            file_size = file_path.stat().st_size
            file_size_str = f"{file_size:,} bytes"
        except OSError:
            file_size_str = "Unknown"

        # Build category-specific checkboxes
        category_checkboxes = self._get_category_checkboxes(category)

        action_content = f"""# New File Received: {file_path.name}

## Classification (Silver Tier)
- **Category:** {category}
- **Reason:** {reason}
- **Auto-Classified:** Yes

## Details
- **Original Name:** {file_path.name}
- **Received:** {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
- **File Size:** {file_size_str}
- **File Type:** {suffix.upper().lstrip('.')}
- **MD5 Hash:** {calculate_md5(file_path)[:12]}...

## Location
- **Original:** [[Inbox/{file_path.name}|{file_path.name}]]
- **Archived Copy:** [[{dest_path.parent.name}/{dest_path.name}|{dest_path.name}]]

## Action Required
{category_checkboxes}

## Notes
_Add any relevant notes or context here._

---
*Auto-generated by File Watcher (Silver Tier)*
"""

        with open(action_path, "w", encoding="utf-8") as f:
            f.write(action_content)

        print(f"[INFO] Created action item: {action_filename}")

    def _get_category_checkboxes(self, category: str) -> str:
        """Get category-specific action checkboxes."""
        checkboxes = {
            CATEGORY_PLAN: """- [ ] Review plan details and timeline
- [ ] Add to project tracking
- [ ] Assign stakeholders
- [ ] Schedule review meeting""",
            
            CATEGORY_SKILLS: """- [ ] Review training/certification details
- [ ] Check if relevant to current role
- [ ] Consider for professional development
- [ ] Add to skills inventory if completed""",
            
            CATEGORY_PENDING_APPROVAL: """- [ ] **REQUIRES APPROVAL** - Review immediately
- [ ] Verify amounts and details
- [ ] Check against budget
- [ ] Route to appropriate approver""",
            
            CATEGORY_DONE: """- [ ] Verify completion status
- [ ] Archive for reference
- [ ] Update project status if applicable
- [ ] Mark as filed""",
            
            CATEGORY_NEEDS_ACTION: """- [ ] Review and determine category
- [ ] Immediate action needed?
- [ ] Approval required (if involves money > $50)?
- [ ] Delegate to someone?
- [ ] File for reference?"""
        }
        return checkboxes.get(category, "- [ ] Review and process")


def ensure_folders_exist():
    """Ensure required folders exist."""
    folders = [
        INBOX_FOLDER,
        NEEDS_ACTION_FOLDER,
        PLAN_FOLDER,
        SKILLS_FOLDER,
        PENDING_APPROVAL_FOLDER,
        DONE_FOLDER,
        LOGS_FOLDER
    ]
    
    for folder in folders:
        folder.mkdir(exist_ok=True)
    
    print(f"[INFO] Monitoring Inbox: {INBOX_FOLDER}")
    print(f"[INFO] Classification Folders: Plan, Skills, Pending_Approval, Done")
    print(f"[INFO] Action Items: {NEEDS_ACTION_FOLDER}")
    print(f"[INFO] Logs: {LOGS_FOLDER}")


def main():
    """Start the file watcher."""
    ensure_folders_exist()

    event_handler = FileDropHandler()
    observer = Observer()
    observer.schedule(event_handler, str(INBOX_FOLDER), recursive=False)
    observer.start()

    print("[INFO] File watcher started (Silver Tier). Press Ctrl+C to stop.")
    print("[INFO] Deduplication: MD5 hash cache (in-memory, session-only)")
    print("[INFO] Events: on_created only (ignores on_modified, on_moved)")
    print("[INFO] Classification: Automatic based on filename/content patterns")
    print("")
    print("[INFO] Classification Rules:")
    print("  - Plan: strategy, roadmap, timeline, proposal, objectives")
    print("  - Skills: training, certification, course, tutorial, learning")
    print("  - Pending_Approval: invoice, payment, contract, agreement")
    print("  - Done: completed, finished, final, report")
    print("  - Needs_Action: unclassified files (default)")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
        print("\n[INFO] File watcher stopped.")

    observer.join()


if __name__ == "__main__":
    main()
