"""
Utility functions for the novel scraper application.
"""

import os
import re
import logging
from logging.handlers import RotatingFileHandler
import queue
import threading
import time
from typing import Callable, Any, Optional, List
from pathlib import Path
import customtkinter as ctk

logger = logging.getLogger(__name__)


def sanitize_filename(filename: str) -> str:
    """Sanitize a string to be safe for use as a filename."""
    # Remove or replace invalid characters
    filename = re.sub(r'[<>:"/\\|?*]', '_', filename)
    # Remove multiple consecutive underscores
    filename = re.sub(r'_+', '_', filename)
    # Remove leading/trailing whitespace and underscores
    filename = filename.strip(' _')
    # Limit length
    if len(filename) > 200:
        filename = filename[:200]
    return filename


def setup_logging(log_level: str = "DEBUG") -> None:
    """Set up verbose app + SDK logging."""
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)

    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(logging.DEBUG)

    log_format = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(filename)s:%(lineno)d | %(message)s"
    )

    console_handler = logging.StreamHandler()
    console_handler.setLevel(getattr(logging, log_level.upper(), logging.DEBUG))
    console_handler.setFormatter(log_format)

    app_file_handler = RotatingFileHandler(
        log_dir / "novel_scraper.log",
        maxBytes=5_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    app_file_handler.setLevel(logging.DEBUG)
    app_file_handler.setFormatter(log_format)

    sdk_file_handler = RotatingFileHandler(
        log_dir / "sdk_raw.log",
        maxBytes=10_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    sdk_file_handler.setLevel(logging.DEBUG)
    sdk_file_handler.setFormatter(log_format)

    root.addHandler(console_handler)
    root.addHandler(app_file_handler)
    root.addHandler(sdk_file_handler)

    logging.getLogger(__name__).setLevel(logging.DEBUG)
    logging.getLogger("openai").setLevel(logging.DEBUG)
    logging.getLogger("httpx").setLevel(logging.DEBUG)
    logging.getLogger("httpcore").setLevel(logging.DEBUG)
    logging.getLogger("edge_tts").setLevel(logging.DEBUG)
    logging.getLogger("aiohttp").setLevel(logging.DEBUG)
    logging.getLogger("asyncio").setLevel(logging.DEBUG)
    logging.getLogger("websockets").setLevel(logging.DEBUG)







class ThreadSafeGUI:
    """Thread-safe GUI communication using queues."""
    
    def __init__(self, root: ctk.CTk):
        self.root = root
        self.message_queue = queue.Queue()
        self.root.after(100, self.process_queue)
    
    def process_queue(self):
        """Process messages from background threads."""
        try:
            while True:
                callback, args, kwargs = self.message_queue.get_nowait()
                try:
                    callback(*args, **kwargs)
                except Exception as e:
                    logger.error(f"Error in GUI callback: {e}")
        except queue.Empty:
            pass
        self.root.after(100, self.process_queue)
    
    def safe_call(self, callback: Callable, *args, **kwargs):
        """Safely call GUI functions from background threads."""
        self.message_queue.put((callback, args, kwargs))


class ProgressTracker:
    """Track and report progress for long-running operations."""
    
    def __init__(self, total: int, callback: Optional[Callable[[float, str], None]] = None):
        self.total = total
        self.current = 0
        self.callback = callback
        self._lock = threading.Lock()
    
    def update(self, increment: int = 1, message: str = ""):
        """Update progress."""
        with self._lock:
            self.current += increment
            progress = self.current / self.total if self.total > 0 else 0
            
            if self.callback:
                self.callback(progress, message)
    
    def set_progress(self, current: int, message: str = ""):
        """Set absolute progress."""
        with self._lock:
            self.current = current
            progress = self.current / self.total if self.total > 0 else 0
            
            if self.callback:
                self.callback(progress, message)


class FileManager:
    """Handle file operations for saving novels."""
    
    @staticmethod
    def save_novel(novel_data, output_path: str, progress_callback: Optional[Callable] = None) -> bool:
        """Save novel data to a text file."""
        try:
            with open(output_path, 'w', encoding='utf-8') as f:
                # Write header
                f.write(f"Title: {novel_data.title}\n")
                f.write(f"Source: {novel_data.source_url}\n")
                f.write(f"Chapters: {len(novel_data.chapters)}\n")
                f.write("=" * 50 + "\n\n")
                
                # Write chapters
                for i, chapter in enumerate(novel_data.chapters):
                    if progress_callback:
                        progress_callback(i / len(novel_data.chapters), f"Saving chapter {i+1}")
                    
                    f.write(f"Chapter {chapter.number}: {chapter.title}\n")
                    f.write("-" * 30 + "\n\n")
                    
                    if chapter.content:
                        f.write(chapter.content)
                    else:
                        f.write("[Content not available]")
                    
                    f.write("\n\n" + "=" * 50 + "\n\n")
            
            logger.info(f"Novel saved successfully to {output_path}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to save novel: {e}")
            return False
    
    @staticmethod
    def get_safe_filename(title: str, extension: str = ".txt") -> str:
        """Get a safe filename for the novel."""
        safe_title = sanitize_filename(title)
        return f"{safe_title}{extension}"
    
    @staticmethod
    def save_individual_chapter(chapter, output_path: str) -> bool:
        """Save a single chapter to a text file."""
        try:
            with open(output_path, 'w', encoding='utf-8') as f:
                # Write chapter header
                f.write(f"Chapter {chapter.number}: {chapter.title}\n")
                f.write("=" * 50 + "\n\n")
                
                # Write chapter content
                if chapter.content:
                    f.write(chapter.content)
                else:
                    f.write("[Content not available]")
                
                f.write("\n")
            
            logger.info(f"Chapter saved successfully to {output_path}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to save chapter to {output_path}: {e}")
            return False


class ValidationUtils:
    """Utility functions for validation."""
    
    @staticmethod
    def is_valid_url(url: str) -> bool:
        """Check if a URL is valid."""
        url_pattern = re.compile(
            r'^https?://'  # http:// or https://
            r'(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,6}\.?|'  # domain...
            r'localhost|'  # localhost...
            r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'  # ...or ip
            r'(?::\d+)?'  # optional port
            r'(?:/?|[/?]\S+)$', re.IGNORECASE)
        return url_pattern.match(url) is not None
    
    @staticmethod
    def validate_novel_data(novel_data) -> List[str]:
        """Validate novel data and return list of issues."""
        issues = []
        
        if not novel_data:
            issues.append("No novel data provided")
            return issues
        
        if not novel_data.title or novel_data.title.strip() == "":
            issues.append("Novel title is empty")
        
        if not novel_data.chapters:
            issues.append("No chapters found")
        else:
            for i, chapter in enumerate(novel_data.chapters):
                if not chapter.title or chapter.title.strip() == "":
                    issues.append(f"Chapter {i+1} has no title")
                if not chapter.url:
                    issues.append(f"Chapter {i+1} has no URL")
        
        return issues


class RateLimiter:
    """Simple rate limiter to be respectful to websites."""
    
    def __init__(self, max_requests: int = 10, time_window: int = 60):
        self.max_requests = max_requests
        self.time_window = time_window
        self.requests = []
        self._lock = threading.Lock()
    
    def can_make_request(self) -> bool:
        """Check if we can make a request without exceeding rate limit."""
        with self._lock:
            now = time.time()
            # Remove old requests outside the time window
            self.requests = [req_time for req_time in self.requests if now - req_time < self.time_window]
            
            return len(self.requests) < self.max_requests
    
    def record_request(self):
        """Record that a request was made."""
        with self._lock:
            self.requests.append(time.time())
    
    def wait_if_needed(self):
        """Wait if we need to respect rate limits."""
        if not self.can_make_request():
            sleep_time = self.time_window - (time.time() - self.requests[0])
            if sleep_time > 0:
                logger.info(f"Rate limiting: sleeping for {sleep_time:.1f} seconds")
                time.sleep(sleep_time)


class ErrorHandler:
    """Centralized error handling and reporting."""
    
    @staticmethod
    def handle_scraping_error(error: Exception, context: str = "") -> str:
        """Handle and format scraping errors."""
        error_msg = str(error)
        
        if "timeout" in error_msg.lower():
            return f"Request timed out. The website might be slow or unavailable. {context}"
        elif "connection" in error_msg.lower():
            return f"Connection error. Please check your internet connection. {context}"
        elif "404" in error_msg:
            return f"Page not found (404). The URL might be incorrect. {context}"
        elif "403" in error_msg:
            return f"Access forbidden (403). The website might be blocking requests. {context}"
        elif "selenium" in error_msg.lower():
            return f"Browser automation failed. Please try again. {context}"
        else:
            return f"An unexpected error occurred: {error_msg}. {context}"
    
    @staticmethod
    def log_and_notify(error: Exception, context: str = ""):
        """Log error and return user-friendly message."""
        logger.error(f"Error in {context}: {error}")
        return ErrorHandler.handle_scraping_error(error, context)


def create_loading_dialog(parent, title: str = "Loading...", message: str = "Please wait"):
    """Create a simple loading dialog."""
    dialog = ctk.CTkToplevel(parent)
    dialog.title(title)
    dialog.geometry("300x150")
    dialog.transient(parent)
    dialog.grab_set()
    
    # Center the dialog
    dialog.update_idletasks()
    x = (dialog.winfo_screenwidth() // 2) - (300 // 2)
    y = (dialog.winfo_screenheight() // 2) - (150 // 2)
    dialog.geometry(f"300x150+{x}+{y}")
    
    # Content
    label = ctk.CTkLabel(dialog, text=message, font=ctk.CTkFont(size=14))
    label.pack(pady=20)
    
    progress = ctk.CTkProgressBar(dialog, width=200)
    progress.pack(pady=10)
    progress.set(0)
    
    return dialog, progress


def format_file_size(size_bytes: int) -> str:
    """Format file size in human readable format."""
    if size_bytes == 0:
        return "0 B"
    
    size_names = ["B", "KB", "MB", "GB"]
    i = 0
    while size_bytes >= 1024 and i < len(size_names) - 1:
        size_bytes /= 1024.0
        i += 1
    
    return f"{size_bytes:.1f} {size_names[i]}"


def get_app_version() -> str:
    """Get application version."""
    return "2.0.0"


def get_supported_sites() -> List[str]:
    """Get list of supported sites for display."""
    from config import config_manager
    return config_manager.get_supported_domains()
