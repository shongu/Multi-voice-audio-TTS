"""
Home page GUI for the Novel Scraper application.
"""

import customtkinter as ctk
import logging
from utils import get_app_version

logger = logging.getLogger(__name__)


class HomePageGUI(ctk.CTk):
    """Home page with navigation to the main scraper."""
    
    def __init__(self):
        super().__init__()
        
        # Configure appearance
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")
        
        # Setup window
        self._setup_window()
        self._create_widgets()
        self._setup_layout()
        
        logger.info("Home page initialized successfully")
    
    def _setup_window(self):
        """Configure the main window."""
        self.title("Novel Scraper - Home")
        self.geometry("800x600")
        self.minsize(600, 400)
        
        # Center window on screen
        self.update_idletasks()
        x = (self.winfo_screenwidth() // 2) - (800 // 2)
        y = (self.winfo_screenheight() // 2) - (600 // 2)
        self.geometry(f"800x600+{x}+{y}")
        
        # Configure grid weights
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
    
    def _create_widgets(self):
        """Create all GUI widgets."""
        # Title Frame
        self.title_frame = ctk.CTkFrame(self)
        
        # Main title
        self.title_label = ctk.CTkLabel(
            self.title_frame,
            text="📚 Novel Scraper",
            font=ctk.CTkFont(size=48, weight="bold"),
            text_color=("#1f538d", "#14375e")
        )
        
        # Subtitle
        self.subtitle_label = ctk.CTkLabel(
            self.title_frame,
            text="Download your favorite novels with ease",
            font=ctk.CTkFont(size=18),
            text_color="gray"
        )
        
        # Version info
        self.version_label = ctk.CTkLabel(
            self.title_frame,
            text=f"Version {get_app_version()}",
            font=ctk.CTkFont(size=12),
            text_color="gray"
        )
        
        # Content Frame
        self.content_frame = ctk.CTkFrame(self)
        
        # Features section
        self.features_label = ctk.CTkLabel(
            self.content_frame,
            text="✨ Features",
            font=ctk.CTkFont(size=24, weight="bold")
        )
        
        # Features list
        self.features_text = ctk.CTkTextbox(
            self.content_frame,
            height=200,
            font=ctk.CTkFont(size=14),
            wrap="word"
        )
        
        features_content = """• Support for multiple novel websites
• Batch chapter downloading
• Individual chapter selection
• Range selection (e.g., chapters 1-50)
• Progress tracking and status updates
• Organized file output
• Dark theme interface
• Cross-platform compatibility"""
        
        self.features_text.insert("1.0", features_content)
        self.features_text.configure(state="disabled")
        
        # Supported sites info
        self.sites_label = ctk.CTkLabel(
            self.content_frame,
            text="🌐 Supported Sites",
            font=ctk.CTkFont(size=20, weight="bold")
        )
        
        self.sites_text = ctk.CTkTextbox(
            self.content_frame,
            height=120,
            font=ctk.CTkFont(size=12),
            wrap="word"
        )
        
        sites_content = """• novlove.com
• wuxiaworld.com
• lightnovelworld.com
• And many more..."""
        
        self.sites_text.insert("1.0", sites_content)
        self.sites_text.configure(state="disabled")
        
        # Navigation Frame
        self.nav_frame = ctk.CTkFrame(self)
        
        # Start button
        self.start_button = ctk.CTkButton(
            self.nav_frame,
            text="🚀 Start Scraping",
            font=ctk.CTkFont(size=20, weight="bold"),
            height=50,
            command=self._start_scraping
        )
        
        self.tts_button = ctk.CTkButton(
            self.nav_frame,
            text="🎤 Text-to-Speech",
            font=ctk.CTkFont(size=20, weight="bold"),
            height=50,
            command=self._start_tts
        )
        
        # Instructions
        self.instructions_label = ctk.CTkLabel(
            self.nav_frame,
            text="Choose an option above to get started",
            font=ctk.CTkFont(size=14),
            text_color="gray"
        )
    
    def _setup_layout(self):
        """Setup the layout of all widgets."""
        # Title frame
        self.title_frame.grid(row=0, column=0, padx=20, pady=20, sticky="ew")
        self.title_frame.grid_columnconfigure(0, weight=1)
        
        self.title_label.grid(row=0, column=0, pady=(0, 10))
        self.subtitle_label.grid(row=1, column=0, pady=(0, 5))
        self.version_label.grid(row=2, column=0)
        
        # Content frame
        self.content_frame.grid(row=1, column=0, padx=20, pady=(0, 20), sticky="nsew")
        self.content_frame.grid_columnconfigure(0, weight=1)
        
        self.features_label.grid(row=0, column=0, pady=(20, 10), sticky="w")
        self.features_text.grid(row=1, column=0, padx=20, pady=(0, 20), sticky="ew")
        
        self.sites_label.grid(row=2, column=0, pady=(0, 10), sticky="w")
        self.sites_text.grid(row=3, column=0, padx=20, pady=(0, 20), sticky="ew")
        
        # Navigation frame
        self.nav_frame.grid(row=2, column=0, padx=20, pady=(0, 20), sticky="ew")
        self.nav_frame.grid_columnconfigure(0, weight=1)
        self.nav_frame.grid_columnconfigure(1, weight=1)
        
        self.start_button.grid(row=0, column=0, padx=10, pady=20, sticky="ew")
        self.tts_button.grid(row=0, column=1, padx=10, pady=20, sticky="ew")
        self.instructions_label.grid(row=1, column=0, columnspan=2, pady=(0, 20))
    
    def _start_scraping(self):
        """Open the main scraper application."""
        logger.info("User clicked start scraping button")
        
        # Hide the home page
        self.withdraw()
        
        # Import and create the main scraper GUI
        from gui import NovelScraperGUI
        self.scraper_app = NovelScraperGUI()
        
        # Set up callback to show home page when scraper closes
        self.scraper_app.protocol("WM_DELETE_WINDOW", self._on_scraper_close)
        
        # Show the scraper
        self.scraper_app.mainloop()
        
        # When mainloop exits (either by back button or window close), clean up
        self._cleanup_scraper()
    
    def _start_tts(self):
        """Open the TTS application."""
        logger.info("User clicked TTS button")
        
        # Hide the home page
        self.withdraw()
        
        # Import and create the TTS GUI
        from tts_gui import TTSGUI
        self.tts_app = TTSGUI()
        
        # Set up callback to show home page when TTS closes
        self.tts_app.protocol("WM_DELETE_WINDOW", self._on_tts_close)
        
        # Show the TTS app
        self.tts_app.mainloop()
        
        # When mainloop exits (either by back button or window close), clean up
        self._cleanup_tts()
    
    def _on_scraper_close(self):
        """Handle when the scraper window is closed."""
        logger.info("Scraper window closed, returning to home page")
        
        # Clean up and show home page
        self._cleanup_scraper()
    
    def _on_tts_close(self):
        """Handle when the TTS window is closed."""
        logger.info("TTS window closed, returning to home page")
        
        # Clean up and show home page
        self._cleanup_tts()
    
    def _cleanup_scraper(self):
        """Clean up the scraper app and show home page."""
        # Destroy the scraper app if it exists
        if hasattr(self, 'scraper_app'):
            try:
                self.scraper_app.destroy()
            except:
                pass  # Ignore errors if already destroyed
            delattr(self, 'scraper_app')
        
        # Show the home page again
        self.deiconify()
    
    def _cleanup_tts(self):
        """Clean up the TTS app and show home page."""
        # Destroy the TTS app if it exists
        if hasattr(self, 'tts_app'):
            try:
                self.tts_app.destroy()
            except:
                pass  # Ignore errors if already destroyed
            delattr(self, 'tts_app')
        
        # Show the home page again
        self.deiconify()
    
    def run(self):
        """Start the home page application."""
        self.mainloop()
