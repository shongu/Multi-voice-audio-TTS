"""
GUI components for the novel scraper application.
Uses CustomTkinter for modern appearance and proper threading.
"""

import asyncio
import threading
import os
import customtkinter as ctk
from tkinter import filedialog, messagebox
from typing import Optional, Callable
import logging

from scraper import NovelScraper, AsyncNovelDownloader, NovelData
from utils import (
    ThreadSafeGUI, ProgressTracker, FileManager, ValidationUtils,
    ErrorHandler, create_loading_dialog, get_supported_sites
)
from config import config_manager

logger = logging.getLogger(__name__)


class NovelScraperGUI(ctk.CTk):
    """Main GUI application for the novel scraper."""
    
    def __init__(self):
        super().__init__()
        
        # Initialize components
        self.scraper = NovelScraper()
        self.thread_safe_gui = ThreadSafeGUI(self)
        self.novel_data: Optional[NovelData] = None
        self.download_thread: Optional[threading.Thread] = None
        self.selected_chapters: dict = {}  # Track which chapters are selected
        self.large_dataset_mode = False  # Flag for handling large datasets
        
        # Configure appearance
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")
        
        # Setup GUI
        self._setup_window()
        self._create_widgets()
        self._setup_layout()
        
        logger.info("GUI initialized successfully")
    
    def _setup_window(self):
        """Configure the main window."""
        self.title("Novel Scraper v2.0")
        self.geometry("1200x700")  # Wider window for side panel
        self.minsize(1000, 600)
        
        # Center window on screen
        self.update_idletasks()
        x = (self.winfo_screenwidth() // 2) - (1200 // 2)
        y = (self.winfo_screenheight() // 2) - (700 // 2)
        self.geometry(f"1200x700+{x}+{y}")
        
        # Configure grid weights for main content and side panel
        self.grid_columnconfigure(0, weight=3)  # Main content area
        self.grid_columnconfigure(1, weight=1)  # Side panel
        self.grid_rowconfigure(1, weight=1)
    
    def _create_widgets(self):
        """Create all GUI widgets."""
        # Main Content Area
        self.main_content_frame = ctk.CTkFrame(self)
        self.main_content_frame.grid_rowconfigure(2, weight=1)  # Changed from 1 to 2 to make room for nav
        self.main_content_frame.grid_columnconfigure(0, weight=1)
        
        # Navigation Frame
        self.nav_frame = ctk.CTkFrame(self.main_content_frame)
        self.nav_frame.grid_columnconfigure(1, weight=1)
        
        self.back_button = ctk.CTkButton(
            self.nav_frame,
            text="← Back to Home",
            font=ctk.CTkFont(size=12),
            width=120,
            height=30,
            command=self._go_back_to_home
        )
        
        self.title_label = ctk.CTkLabel(
            self.nav_frame,
            text="Novel Scraper",
            font=ctk.CTkFont(size=18, weight="bold")
        )
        
        # URL Input Frame
        self.url_frame = ctk.CTkFrame(self.main_content_frame)
        self.url_frame.grid_columnconfigure(0, weight=1)
        
        self.url_label = ctk.CTkLabel(
            self.url_frame,
            text="Novel URL:",
            font=ctk.CTkFont(size=14, weight="bold")
        )
        
        self.url_entry = ctk.CTkEntry(
            self.url_frame,
            placeholder_text="Enter the novel's table of contents URL...",
            height=35,
            font=ctk.CTkFont(size=12)
        )
        
        # Chapter Selection Frame
        self.chapter_selection_frame = ctk.CTkFrame(self.main_content_frame)
        self.chapter_selection_frame.grid_columnconfigure(1, weight=1)
        
        self.chapter_limit_label = ctk.CTkLabel(
            self.chapter_selection_frame,
            text="Max Chapters:",
            font=ctk.CTkFont(size=12)
        )
        
        self.chapter_limit_entry = ctk.CTkEntry(
            self.chapter_selection_frame,
            placeholder_text="All",
            width=80,
            height=30,
            font=ctk.CTkFont(size=12)
        )
        
        self.fetch_button = ctk.CTkButton(
            self.url_frame,
            text="Fetch Chapters",
            command=self._start_fetching_chapters,
            height=35,
            font=ctk.CTkFont(size=12, weight="bold")
        )
        
        # Info Frame
        self.info_frame = ctk.CTkFrame(self.main_content_frame)
        self.info_frame.grid_columnconfigure(0, weight=1)
        
        self.supported_sites_label = ctk.CTkLabel(
            self.info_frame,
            text=f"Supported sites: {', '.join(get_supported_sites()[:5])}{'...' if len(get_supported_sites()) > 5 else ''}",
            font=ctk.CTkFont(size=10),
            text_color="gray"
        )
        
        # Chapters Display Frame (simplified)
        self.chapters_frame = ctk.CTkFrame(self.main_content_frame)
        self.chapters_frame.grid_rowconfigure(1, weight=1)
        self.chapters_frame.grid_columnconfigure(0, weight=1)
        
        self.chapters_label = ctk.CTkLabel(
            self.chapters_frame,
            text="Chapters",
            font=ctk.CTkFont(size=16, weight="bold")
        )
        
        # Simple text display for chapters (no checkboxes)
        self.chapters_text_display = ctk.CTkScrollableFrame(
            self.chapters_frame,
            label_text=""
        )
        
        # Side Panel for Selection Controls
        self.side_panel = ctk.CTkFrame(self)
        self.side_panel.grid_rowconfigure(0, weight=1)
        
        # Selection Controls Frame
        self.selection_controls_frame = ctk.CTkFrame(self.side_panel)
        
        # Selection title
        self.selection_title = ctk.CTkLabel(
            self.selection_controls_frame,
            text="Chapter Selection",
            font=ctk.CTkFont(size=16, weight="bold")
        )
        
        # Selection summary
        self.selection_summary = ctk.CTkLabel(
            self.selection_controls_frame,
            text="Selected: 0 chapters",
            font=ctk.CTkFont(size=12),
            text_color="gray"
        )
        
        # Bulk selection buttons
        self.select_all_button = ctk.CTkButton(
            self.selection_controls_frame,
            text="Select All",
            command=self._select_all_chapters,
            height=35,
            font=ctk.CTkFont(size=12, weight="bold")
        )
        
        self.select_none_button = ctk.CTkButton(
            self.selection_controls_frame,
            text="Select None",
            command=self._select_none_chapters,
            height=35,
            font=ctk.CTkFont(size=12, weight="bold")
        )
        
        # Range selection
        self.range_label = ctk.CTkLabel(
            self.selection_controls_frame,
            text="Select Range:",
            font=ctk.CTkFont(size=12, weight="bold")
        )
        
        self.from_chapter_entry = ctk.CTkEntry(
            self.selection_controls_frame,
            placeholder_text="From chapter...",
            height=30,
            font=ctk.CTkFont(size=11)
        )
        
        self.to_chapter_entry = ctk.CTkEntry(
            self.selection_controls_frame,
            placeholder_text="To chapter...",
            height=30,
            font=ctk.CTkFont(size=11)
        )
        
        self.select_range_button = ctk.CTkButton(
            self.selection_controls_frame,
            text="Select Range",
            command=self._select_chapter_range,
            height=30,
            font=ctk.CTkFont(size=11)
        )
        
        # Individual chapter selection
        self.individual_label = ctk.CTkLabel(
            self.selection_controls_frame,
            text="Add Specific Chapter:",
            font=ctk.CTkFont(size=12, weight="bold")
        )
        
        self.individual_chapter_entry = ctk.CTkEntry(
            self.selection_controls_frame,
            placeholder_text="Chapter number...",
            height=30,
            font=ctk.CTkFont(size=11)
        )
        
        self.add_chapter_button = ctk.CTkButton(
            self.selection_controls_frame,
            text="Add Chapter",
            command=self._add_individual_chapter,
            height=30,
            font=ctk.CTkFont(size=11)
        )
        
        # Selected chapters list
        self.selected_chapters_frame = ctk.CTkFrame(self.side_panel)
        self.selected_chapters_frame.grid_rowconfigure(1, weight=1)
        
        self.selected_list_label = ctk.CTkLabel(
            self.selected_chapters_frame,
            text="Selected Chapters:",
            font=ctk.CTkFont(size=14, weight="bold")
        )
        
        self.selected_chapters_list = ctk.CTkScrollableFrame(
            self.selected_chapters_frame,
            label_text=""
        )
        
        # Controls Frame
        self.controls_frame = ctk.CTkFrame(self.main_content_frame)
        self.controls_frame.grid_columnconfigure(1, weight=1)
        
        self.download_button = ctk.CTkButton(
            self.controls_frame,
            text="Download All as One File",
            command=self._start_downloading_novel,
            state="disabled",
            height=40,
            font=ctk.CTkFont(size=14, weight="bold")
        )
        
        self.download_individual_button = ctk.CTkButton(
            self.controls_frame,
            text="Download Individual Chapters",
            command=self._start_downloading_individual,
            state="disabled",
            height=40,
            font=ctk.CTkFont(size=14, weight="bold")
        )
        
        self.settings_button = ctk.CTkButton(
            self.controls_frame,
            text="Settings",
            command=self._show_settings,
            height=35,
            width=100
        )
        
        # Status Frame
        self.status_frame = ctk.CTkFrame(self.main_content_frame)
        self.status_frame.grid_columnconfigure(0, weight=1)
        
        self.status_label = ctk.CTkLabel(
            self.status_frame,
            text="Ready",
            font=ctk.CTkFont(size=12),
            anchor="w"
        )
        
        self.progress_bar = ctk.CTkProgressBar(
            self.status_frame,
            height=20
        )
        self.progress_bar.set(0)
    
    def _setup_layout(self):
        """Arrange widgets in the window."""
        # Main Content Area (left side)
        self.main_content_frame.grid(row=0, column=0, padx=(20, 10), pady=20, sticky="nsew")
        
        # Navigation Frame
        self.nav_frame.grid(row=0, column=0, padx=10, pady=(0, 10), sticky="ew")
        self.back_button.grid(row=0, column=0, padx=10, pady=10, sticky="w")
        self.title_label.grid(row=0, column=1, padx=10, pady=10)
        
        # URL Frame
        self.url_frame.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="ew")
        self.url_label.grid(row=0, column=0, padx=10, pady=10, sticky="w")
        self.url_entry.grid(row=1, column=0, padx=10, pady=(0, 5), sticky="ew")
        self.fetch_button.grid(row=2, column=0, padx=10, pady=(0, 10), sticky="e")
        
        # Chapter Selection Frame
        self.chapter_selection_frame.grid(row=2, column=0, padx=10, pady=(0, 10), sticky="ew")
        self.chapter_limit_label.grid(row=0, column=0, padx=(0, 10), pady=5, sticky="w")
        self.chapter_limit_entry.grid(row=0, column=1, padx=(0, 10), pady=5, sticky="w")
        
        # Info Frame
        self.info_frame.grid(row=3, column=0, padx=10, pady=(0, 10), sticky="ew")
        self.supported_sites_label.grid(row=0, column=0, padx=10, pady=5, sticky="w")
        
        # Chapters Display Frame
        self.chapters_frame.grid(row=4, column=0, padx=10, pady=(0, 10), sticky="nsew")
        self.chapters_label.grid(row=0, column=0, padx=15, pady=15, sticky="w")
        self.chapters_text_display.grid(row=1, column=0, padx=15, pady=(0, 15), sticky="nsew")
        
        # Controls Frame
        self.controls_frame.grid(row=5, column=0, padx=10, pady=(0, 10), sticky="ew")
        self.download_button.grid(row=0, column=0, padx=10, pady=5, sticky="ew")
        self.download_individual_button.grid(row=1, column=0, padx=10, pady=5, sticky="ew")
        self.settings_button.grid(row=0, column=1, rowspan=2, padx=10, pady=10)
        
        # Status Frame
        self.status_frame.grid(row=6, column=0, padx=10, pady=(0, 10), sticky="ew")
        self.status_label.grid(row=0, column=0, padx=10, pady=5, sticky="ew")
        self.progress_bar.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="ew")
        
        # Side Panel (right side)
        self.side_panel.grid(row=0, column=1, padx=(10, 20), pady=20, sticky="nsew")
        
        # Selection Controls Frame
        self.selection_controls_frame.grid(row=0, column=0, padx=15, pady=15, sticky="nsew")
        
        # Selection controls layout
        self.selection_title.grid(row=0, column=0, columnspan=2, padx=10, pady=(0, 10), sticky="w")
        self.selection_summary.grid(row=1, column=0, columnspan=2, padx=10, pady=(0, 15), sticky="w")
        
        # Bulk selection buttons
        self.select_all_button.grid(row=2, column=0, columnspan=2, padx=10, pady=5, sticky="ew")
        self.select_none_button.grid(row=3, column=0, columnspan=2, padx=10, pady=5, sticky="ew")
        
        # Range selection
        self.range_label.grid(row=4, column=0, columnspan=2, padx=10, pady=(15, 5), sticky="w")
        self.from_chapter_entry.grid(row=5, column=0, columnspan=2, padx=10, pady=2, sticky="ew")
        self.to_chapter_entry.grid(row=6, column=0, columnspan=2, padx=10, pady=2, sticky="ew")
        self.select_range_button.grid(row=7, column=0, columnspan=2, padx=10, pady=5, sticky="ew")
        
        # Individual chapter selection
        self.individual_label.grid(row=8, column=0, columnspan=2, padx=10, pady=(15, 5), sticky="w")
        self.individual_chapter_entry.grid(row=9, column=0, columnspan=2, padx=10, pady=2, sticky="ew")
        self.add_chapter_button.grid(row=10, column=0, columnspan=2, padx=10, pady=5, sticky="ew")
        
        # Selected chapters list
        self.selected_chapters_frame.grid(row=1, column=0, padx=15, pady=(0, 15), sticky="nsew")
        self.selected_list_label.grid(row=0, column=0, padx=10, pady=10, sticky="w")
        self.selected_chapters_list.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="nsew")
    
    def _start_fetching_chapters(self):
        """Start the chapter fetching process in a background thread."""
        url = self.url_entry.get().strip()
        
        if not url:
            self._show_error("Please enter a URL")
            return
        
        if not ValidationUtils.is_valid_url(url):
            self._show_error("Please enter a valid URL")
            return
        
        # Get chapter limit
        chapter_limit = None
        limit_text = self.chapter_limit_entry.get().strip()
        if limit_text:
            try:
                chapter_limit = int(limit_text)
                if chapter_limit <= 0:
                    self._show_error("Chapter limit must be a positive number")
                    return
            except ValueError:
                self._show_error("Chapter limit must be a valid number")
                return
        
        # Reset state
        self.novel_data = None
        self._clear_chapters_display()
        self._update_progress(0)
        self._update_status("Starting to fetch chapters...")
        
        # Disable buttons
        self.fetch_button.configure(state="disabled", text="Fetching...")
        self.download_button.configure(state="disabled")
        self.download_individual_button.configure(state="disabled")
        
        # Start background thread
        thread = threading.Thread(target=self._fetch_chapters_thread, args=(url, chapter_limit), daemon=True)
        thread.start()
    
    def _fetch_chapters_thread(self, url: str, chapter_limit: Optional[int] = None):
        """Background thread for fetching chapters."""
        try:
            self.thread_safe_gui.safe_call(self._update_status, "Connecting to website...")
            
            novel_data = self.scraper.scrape_novel(url, chapter_limit=chapter_limit)
            
            if not novel_data:
                self.thread_safe_gui.safe_call(
                    self._show_error,
                    "Failed to fetch chapters. Please check the URL and try again."
                )
                return
            
            # Validate the data
            issues = ValidationUtils.validate_novel_data(novel_data)
            if issues:
                error_msg = "Issues found with the novel data:\n" + "\n".join(issues)
                self.thread_safe_gui.safe_call(self._show_error, error_msg)
                return
            
            self.novel_data = novel_data
            self.thread_safe_gui.safe_call(self._update_chapters_display)
            
            limit_msg = f" (limited to {chapter_limit})" if chapter_limit else ""
            self.thread_safe_gui.safe_call(
                self._update_status,
                f"Successfully fetched {len(novel_data.chapters)} chapters for '{novel_data.title}'{limit_msg}"
            )
            
        except Exception as e:
            error_msg = ErrorHandler.log_and_notify(e, "fetching chapters")
            self.thread_safe_gui.safe_call(self._show_error, error_msg)
        finally:
            self.thread_safe_gui.safe_call(
                lambda: self.fetch_button.configure(state="normal", text="Fetch Chapters")
            )
            if self.novel_data:
                self.thread_safe_gui.safe_call(
                    lambda: self.download_button.configure(state="normal")
                )
                self.thread_safe_gui.safe_call(
                    lambda: self.download_individual_button.configure(state="normal")
                )
    
    def _start_downloading_novel(self):
        """Start the novel downloading process."""
        logger.info("Download button clicked")
        
        if not self.novel_data:
            logger.error("No novel data available")
            self._show_error("No novel data available. Please fetch chapters first.")
            return
        
        # Get selected chapters
        selected_chapters = self._get_selected_chapters()
        logger.info(f"Selected chapters: {len(selected_chapters)}")
        
        if not selected_chapters:
            logger.error("No chapters selected")
            self._show_error("Please select at least one chapter to download.")
            return
        
        # Get save location
        safe_filename = FileManager.get_safe_filename(self.novel_data.title)
        filepath = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")],
            initialfile=safe_filename,
            title="Save Selected Chapters As..."
        )
        
        if not filepath:
            self._update_status("Download cancelled")
            return
        
        # Disable buttons
        self.download_button.configure(state="disabled", text="Downloading...")
        self.fetch_button.configure(state="disabled")
        self._update_progress(0)
        
        # Start download thread
        self.download_thread = threading.Thread(
            target=self._download_novel_thread,
            args=(filepath, selected_chapters),
            daemon=True
        )
        self.download_thread.start()
    
    def _download_novel_thread(self, filepath: str, selected_chapters: list):
        """Background thread for downloading novel content."""
        try:
            self.thread_safe_gui.safe_call(
                self._update_status,
                f"Downloading {len(selected_chapters)} selected chapters..."
            )
            
            # Create progress tracker
            progress_tracker = ProgressTracker(
                len(selected_chapters),
                callback=self._on_download_progress
            )
            
            # Download content for selected chapters only
            downloader = AsyncNovelDownloader(self.scraper, max_concurrent=3)
            
            # Create a temporary novel data object with only selected chapters
            temp_novel_data = NovelData(
                title=self.novel_data.title,
                chapters=selected_chapters,
                source_url=self.novel_data.source_url,
                domain=self.novel_data.domain
            )
            
            # Run async download in thread
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            try:
                downloaded_chapters = loop.run_until_complete(
                    downloader.download_novel_content(
                        temp_novel_data,
                        progress_callback=lambda ch: progress_tracker.update(1, f"Downloaded: {ch.title}")
                    )
                )
                
                # Create final novel data with downloaded content
                final_novel_data = NovelData(
                    title=self.novel_data.title,
                    chapters=downloaded_chapters,
                    source_url=self.novel_data.source_url,
                    domain=self.novel_data.domain
                )
                
                # Save to file
                self.thread_safe_gui.safe_call(self._update_status, "Saving to file...")
                success = FileManager.save_novel(
                    final_novel_data,
                    filepath,
                    progress_callback=lambda p, msg: self.thread_safe_gui.safe_call(
                        self._update_progress, p
                    )
                )
                
                if success:
                    self.thread_safe_gui.safe_call(
                        self._update_status,
                        f"Success! Novel saved to {filepath}"
                    )
                    self.thread_safe_gui.safe_call(
                        self._show_success,
                        f"Novel downloaded successfully!\nSaved to: {filepath}"
                    )
                else:
                    self.thread_safe_gui.safe_call(
                        self._show_error,
                        "Failed to save the novel to file."
                    )
                    
            finally:
                loop.close()
                
        except Exception as e:
            error_msg = ErrorHandler.log_and_notify(e, "downloading novel")
            self.thread_safe_gui.safe_call(self._show_error, error_msg)
        finally:
            # Always reset buttons regardless of success or failure
            self.thread_safe_gui.safe_call(
                lambda: self.download_button.configure(state="normal", text="Download All as One File")
            )
            self.thread_safe_gui.safe_call(
                lambda: self.fetch_button.configure(state="normal", text="Fetch Chapters")
            )
            self.thread_safe_gui.safe_call(
                lambda: self.download_individual_button.configure(state="normal")
            )
            # Clear the download thread reference
            self.download_thread = None
    
    def _start_downloading_individual(self):
        """Start downloading individual chapters."""
        logger.info("Individual download button clicked")
        
        if not self.novel_data:
            logger.error("No novel data available")
            self._show_error("No novel data available. Please fetch chapters first.")
            return
        
        # Get selected chapters
        selected_chapters = self._get_selected_chapters()
        logger.info(f"Selected chapters for individual download: {len(selected_chapters)}")
        
        if not selected_chapters:
            logger.error("No chapters selected for individual download")
            self._show_error("Please select at least one chapter to download.")
            return
        
        # Get save directory
        from tkinter import filedialog
        save_dir = filedialog.askdirectory(
            title="Select folder to save selected chapters"
        )
        
        if not save_dir:
            self._update_status("Download cancelled")
            return
        
        # Disable buttons
        self.download_individual_button.configure(state="disabled", text="Downloading...")
        self.download_button.configure(state="disabled")
        self.fetch_button.configure(state="disabled")
        self._update_progress(0)
        
        # Start download thread
        self.download_thread = threading.Thread(
            target=self._download_individual_thread,
            args=(save_dir, selected_chapters),
            daemon=True
        )
        self.download_thread.start()
    
# Around line 641-723, update the _download_individual_thread method:
    def _download_individual_thread(self, save_dir: str, selected_chapters: list):
        """Background thread for downloading individual chapters."""
        try:
            self.thread_safe_gui.safe_call(
                self._update_status,
                f"Downloading {len(selected_chapters)} selected chapters individually..."
            )
            
            # Create progress tracker
            progress_tracker = ProgressTracker(
                len(selected_chapters),
                callback=self._on_download_progress
            )
            
            # Download content for selected chapters only
            downloader = AsyncNovelDownloader(self.scraper, max_concurrent=3)
            
            # Create a temporary novel data object with only selected chapters
            temp_novel_data = NovelData(
                title=self.novel_data.title,
                chapters=selected_chapters,
                source_url=self.novel_data.source_url,
                domain=self.novel_data.domain
            )
            
            # Run async download in thread
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            try:
                downloaded_chapters = loop.run_until_complete(
                    downloader.download_novel_content(
                        temp_novel_data,
                        progress_callback=lambda ch: progress_tracker.update(1, f"Downloaded: {ch.title}")
                    )
                )
                
                # Save individual chapters
                self.thread_safe_gui.safe_call(self._update_status, "Saving individual chapters...")
                success_count = 0
                
                for i, chapter in enumerate(downloaded_chapters):
                    progress_tracker.update(0, f"Saving chapter {i+1}: {chapter.title}")
                    
                    # Create safe filename
                    safe_title = FileManager.get_safe_filename(f"Chapter_{chapter.number:04d}_{chapter.title}")
                    filepath = os.path.join(save_dir, f"{safe_title}.txt")
                    
                    # Save chapter
                    if FileManager.save_individual_chapter(chapter, filepath):
                        success_count += 1
                
                if success_count > 0:
                    self.thread_safe_gui.safe_call(
                        self._update_status,
                        f"Success! Saved {success_count} chapters to {save_dir}"
                    )
                    self.thread_safe_gui.safe_call(
                        self._show_success,
                        f"Downloaded {success_count} chapters successfully!\nSaved to: {save_dir}"
                    )
                else:
                    self.thread_safe_gui.safe_call(
                        self._show_error,
                        "Failed to save any chapters."
                    )
                    
            finally:
                loop.close()
                
        except Exception as e:
            error_msg = ErrorHandler.log_and_notify(e, "downloading individual chapters")
            self.thread_safe_gui.safe_call(self._show_error, error_msg)
        finally:
            # Always reset buttons regardless of success or failure
            self.thread_safe_gui.safe_call(
                lambda: self.download_individual_button.configure(
                    state="normal", 
                    text="Download Individual Chapters"
                )
            )
            self.thread_safe_gui.safe_call(
                lambda: self.download_button.configure(state="normal", text="Download All as One File")
            )
            self.thread_safe_gui.safe_call(
                lambda: self.fetch_button.configure(state="normal", text="Fetch Chapters")
            )
            # Clear the download thread reference
            self.download_thread = None
            # Clear the download thread reference
            self.download_thread = None
    
    def _on_download_progress(self, progress: float, message: str):
        """Handle download progress updates."""
        self.thread_safe_gui.safe_call(self._update_progress, progress)
        self.thread_safe_gui.safe_call(self._update_status, message)
    
    def _update_chapters_display(self):
        """Update the chapters display with current novel data as simple text."""
        self._clear_chapters_display()
        
        if not self.novel_data or not self.novel_data.chapters:
            self._update_status("No chapters found")
            return
        
        # Update title
        self.chapters_label.configure(text=f"Chapters for: {self.novel_data.title}")
        
        # Initialize selected chapters (none selected by default)
        self.selected_chapters = {i: False for i in range(len(self.novel_data.chapters))}
        
        # Display chapters as simple text
        chapters_text = f"Found {len(self.novel_data.chapters)} chapters:\n\n"
        
        # Show first 10 and last 10 chapters as preview
        if len(self.novel_data.chapters) > 20:
            # Show first 10 chapters
            for i in range(min(10, len(self.novel_data.chapters))):
                chapter = self.novel_data.chapters[i]
                chapters_text += f"Chapter {chapter.number}: {chapter.title}\n"
            
            chapters_text += f"\n... ({len(self.novel_data.chapters) - 20} chapters in between) ...\n\n"
            
            # Show last 10 chapters
            for i in range(max(0, len(self.novel_data.chapters) - 10), len(self.novel_data.chapters)):
                chapter = self.novel_data.chapters[i]
                chapters_text += f"Chapter {chapter.number}: {chapter.title}\n"
        else:
            # Show all chapters if 20 or fewer
            for chapter in self.novel_data.chapters:
                chapters_text += f"Chapter {chapter.number}: {chapter.title}\n"
        
        # Create text label
        chapters_label = ctk.CTkLabel(
            self.chapters_text_display,
            text=chapters_text,
            font=ctk.CTkFont(size=11),
            justify="left",
            anchor="nw"
        )
        chapters_label.pack(padx=10, pady=10, anchor="nw")
        
        # Update selection summary
        self._update_selection_summary()
    
    def _clear_chapters_display(self):
        """Clear the chapters display."""
        try:
            # Destroy all widgets in the text display frame
            for widget in self.chapters_text_display.winfo_children():
                widget.destroy()
            
            # Clear selected chapters list
            for widget in self.selected_chapters_list.winfo_children():
                widget.destroy()
            
            self.chapters_label.configure(text="Chapters")
            self.selected_chapters = {}
            self._update_selection_summary()
        except Exception as e:
            logger.error(f"Error clearing chapters display: {e}")
    
    def _on_chapter_selection_changed(self, chapter_index: int):
        """Handle chapter selection change."""
        try:
            if (self.novel_data and 
                chapter_index < len(self.novel_data.chapters) and 
                hasattr(self.novel_data.chapters[chapter_index], 'checkbox')):
                
                is_selected = self.novel_data.chapters[chapter_index].checkbox.get() == 1
                self.selected_chapters[chapter_index] = is_selected
                self._update_selected_count()
        except Exception as e:
            logger.error(f"Error in chapter selection callback: {e}")
    
    def _select_all_chapters(self):
        """Select all chapters."""
        if not self.novel_data or not self.novel_data.chapters:
            return
        
        try:
            for i in range(len(self.novel_data.chapters)):
                self.selected_chapters[i] = True
            
            self._update_selection_summary()
            self._update_status(f"Selected all {len(self.novel_data.chapters)} chapters")
        except Exception as e:
            logger.error(f"Error in select all chapters: {e}")
    
    def _select_none_chapters(self):
        """Deselect all chapters."""
        if not self.novel_data or not self.novel_data.chapters:
            return
        
        try:
            for i in range(len(self.novel_data.chapters)):
                self.selected_chapters[i] = False
            
            self._update_selection_summary()
            self._update_status("Deselected all chapters")
        except Exception as e:
            logger.error(f"Error in select none chapters: {e}")
    
    def _select_chapter_range(self):
        """Select chapters in a specific range."""
        try:
            from_text = self.from_chapter_entry.get().strip()
            to_text = self.to_chapter_entry.get().strip()
            
            if not from_text or not to_text:
                self._show_error("Please enter both 'from' and 'to' chapter numbers.")
                return
            
            from_num = int(from_text)
            to_num = int(to_text)
            
            if from_num < 1 or to_num < 1:
                self._show_error("Chapter numbers must be positive.")
                return
            
            if from_num > to_num:
                self._show_error("'From' chapter must be less than or equal to 'To' chapter.")
                return
            
            # Clear all selections first
            self.selected_chapters = {i: False for i in range(len(self.novel_data.chapters))}
            
            # Select chapters in range
            for i, chapter in enumerate(self.novel_data.chapters):
                if from_num <= chapter.number <= to_num:
                    self.selected_chapters[i] = True
            
            self._update_selection_summary()
            
            # Show success message
            selected_count = sum(1 for selected in self.selected_chapters.values() if selected)
            self._update_status(f"Selected {selected_count} chapters from {from_num} to {to_num}")
            
        except ValueError:
            self._show_error("Please enter valid numbers for chapter range.")
        except Exception as e:
            logger.error(f"Error in range selection: {e}")
            self._show_error("Error selecting chapter range.")
    
    
    def _update_selection_summary(self):
        """Update the selection summary in the side panel."""
        if not self.novel_data:
            self.selection_summary.configure(text="Selected: 0 chapters")
            return
        
        selected_count = sum(1 for selected in self.selected_chapters.values() if selected)
        total_count = len(self.novel_data.chapters)
        self.selection_summary.configure(text=f"Selected: {selected_count}/{total_count} chapters")
        
        # Update selected chapters list
        self._update_selected_chapters_list()
    
    def _get_selected_chapters(self):
        """Get list of selected chapters."""
        if not self.novel_data:
            return []
        
        selected_chapters = []
        for i, chapter in enumerate(self.novel_data.chapters):
            if self.selected_chapters.get(i, False):
                selected_chapters.append(chapter)
        
        return selected_chapters
    
    def _update_selected_chapters_list(self):
        """Update the selected chapters list in the side panel."""
        # Clear existing list
        for widget in self.selected_chapters_list.winfo_children():
            widget.destroy()
        
        if not self.novel_data:
            return
        
        # Get selected chapters
        selected_chapter_numbers = []
        for i, selected in self.selected_chapters.items():
            if selected:
                selected_chapter_numbers.append(self.novel_data.chapters[i].number)
        
        # Sort chapter numbers
        selected_chapter_numbers.sort()
        
        # Display selected chapters (limit to first 20 for performance)
        if selected_chapter_numbers:
            display_text = "Selected chapters:\n"
            for i, chapter_num in enumerate(selected_chapter_numbers[:20]):
                display_text += f"• Chapter {chapter_num}\n"
            
            if len(selected_chapter_numbers) > 20:
                display_text += f"... and {len(selected_chapter_numbers) - 20} more"
            
            selected_label = ctk.CTkLabel(
                self.selected_chapters_list,
                text=display_text,
                font=ctk.CTkFont(size=10),
                justify="left",
                anchor="nw"
            )
            selected_label.pack(padx=5, pady=5, anchor="nw")
        else:
            no_selection_label = ctk.CTkLabel(
                self.selected_chapters_list,
                text="No chapters selected",
                font=ctk.CTkFont(size=10),
                text_color="gray"
            )
            no_selection_label.pack(padx=5, pady=5, anchor="nw")
    
    def _add_individual_chapter(self):
        """Add a specific chapter number to selection."""
        try:
            chapter_num = int(self.individual_chapter_entry.get().strip())
            
            # Find the chapter by number
            chapter_found = False
            for i, chapter in enumerate(self.novel_data.chapters):
                if chapter.number == chapter_num:
                    self.selected_chapters[i] = True
                    chapter_found = True
                    break
            
            if chapter_found:
                self._update_selection_summary()
                self.individual_chapter_entry.delete(0, 'end')
                self._update_status(f"Added Chapter {chapter_num} to selection")
            else:
                self._show_error(f"Chapter {chapter_num} not found")
                
        except ValueError:
            self._show_error("Please enter a valid chapter number")
        except Exception as e:
            logger.error(f"Error adding individual chapter: {e}")
            self._show_error("Error adding chapter to selection")
    
    
    def _update_status(self, message: str):
        """Update the status label."""
        self.status_label.configure(text=message)
        logger.info(f"Status: {message}")
    
    def _update_progress(self, value: float):
        """Update the progress bar."""
        self.progress_bar.set(value)
    
    def _show_error(self, message: str):
        """Show an error message."""
        messagebox.showerror("Error", message)
        self._update_status("Error occurred")
        logger.error(f"User error: {message}")
    
    def _show_success(self, message: str):
        """Show a success message."""
        messagebox.showinfo("Success", message)
        logger.info(f"User success: {message}")
    
    def _show_settings(self):
        """Show settings dialog."""
        # Create settings window
        settings_window = ctk.CTkToplevel(self)
        settings_window.title("Settings")
        settings_window.geometry("400x300")
        settings_window.transient(self)
        settings_window.grab_set()
        
        # Center the window
        settings_window.update_idletasks()
        x = (settings_window.winfo_screenwidth() // 2) - (400 // 2)
        y = (settings_window.winfo_screenheight() // 2) - (300 // 2)
        settings_window.geometry(f"400x300+{x}+{y}")
        
        # Settings content
        title_label = ctk.CTkLabel(
            settings_window,
            text="Settings",
            font=ctk.CTkFont(size=18, weight="bold")
        )
        title_label.pack(pady=20)
        
        # Supported sites info
        sites_label = ctk.CTkLabel(
            settings_window,
            text="Supported Sites:",
            font=ctk.CTkFont(size=14, weight="bold")
        )
        sites_label.pack(pady=(20, 10))
        
        sites_text = "\n".join(get_supported_sites())
        sites_display = ctk.CTkTextbox(settings_window, height=150)
        sites_display.pack(padx=20, pady=10, fill="both", expand=True)
        sites_display.insert("1.0", sites_text)
        sites_display.configure(state="disabled")
        
        # Close button
        close_button = ctk.CTkButton(
            settings_window,
            text="Close",
            command=settings_window.destroy
        )
        close_button.pack(pady=10)
    
    def _go_back_to_home(self):
        """Return to the home page."""
        logger.info("User clicked back to home button")
        
        # Close the current scraper window
        self.quit()  # This will exit the mainloop and return control to the home page
    
    
    def run(self):
        """Start the GUI application."""
        logger.info("Starting GUI application")
        self.mainloop()


def main():
    """Main entry point for the GUI application."""
    from utils import setup_logging
    
    # Setup logging
    setup_logging("INFO")
    
    # Create and run the application
    app = NovelScraperGUI()
    app.run()


if __name__ == "__main__":
    main()
