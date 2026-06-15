"""
Main entry point for the Novel Scraper application.
"""

import sys
import os
import logging
from pathlib import Path

# Add the current directory to Python path for imports
current_dir = Path(__file__).parent
sys.path.insert(0, str(current_dir))

from utils import setup_logging, get_app_version
from home_gui import HomePageGUI


def main():
    """Main entry point for the application."""
    try:
        # Setup logging
        setup_logging("DEBUG")
        logger = logging.getLogger(__name__)
        
        logger.info(f"Starting Novel Scraper v%s", get_app_version())
        
        # Create and run the home page application
        app = HomePageGUI()
        app.run()
        
    except KeyboardInterrupt:
        print("\nApplication interrupted by user")
        sys.exit(0)
    except Exception:
        logging.exception("Fatal error in main")
        sys.exit(1)


if __name__ == "__main__":
    main()
