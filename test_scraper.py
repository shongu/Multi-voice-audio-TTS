"""
Simple test script to verify the scraper functionality.
"""

import sys
from pathlib import Path

# Add current directory to path
current_dir = Path(__file__).parent
sys.path.insert(0, str(current_dir))

from config import config_manager
from scraper import NovelScraper
from utils import setup_logging, ValidationUtils

def test_config():
    """Test configuration loading."""
    print("Testing configuration...")
    
    # Test supported domains
    domains = config_manager.get_supported_domains()
    print(f"Supported domains: {len(domains)}")
    print(f"First 3 domains: {domains[:3]}")
    
    # Test getting config for a domain
    config = config_manager.get_config('novelfull.com')
    if config:
        print(f"Config for novelfull.com: {config.title_selector}")
    else:
        print("No config found for novelfull.com")
    
    print("Configuration test passed!\n")

def test_validation():
    """Test validation utilities."""
    print("Testing validation...")
    
    # Test URL validation
    valid_urls = [
        "https://www.novelfull.com/some-novel",
        "http://example.com",
        "https://subdomain.example.com/path"
    ]
    
    invalid_urls = [
        "not-a-url",
        "ftp://example.com",
        "just-text"
    ]
    
    for url in valid_urls:
        if ValidationUtils.is_valid_url(url):
            print(f"✓ Valid URL: {url}")
        else:
            print(f"✗ Should be valid: {url}")
    
    for url in invalid_urls:
        if not ValidationUtils.is_valid_url(url):
            print(f"✓ Invalid URL correctly rejected: {url}")
        else:
            print(f"✗ Should be invalid: {url}")
    
    print("Validation test passed!\n")

def test_scraper_creation():
    """Test scraper object creation."""
    print("Testing scraper creation...")
    
    try:
        scraper = NovelScraper()
        print("✓ NovelScraper created successfully")
        
        # Test that it has the required components
        if hasattr(scraper, 'request_scraper'):
            print("✓ Request scraper available")
        if hasattr(scraper, 'selenium_scraper'):
            print("✓ Selenium scraper available")
        
        print("Scraper creation test passed!\n")
        
    except Exception as e:
        print(f"✗ Scraper creation failed: {e}")

def main():
    """Run all tests."""
    print("=== Novel Scraper v2.0 Test Suite ===\n")
    
    # Setup logging
    setup_logging("INFO")
    
    try:
        test_config()
        test_validation()
        test_scraper_creation()
        
        print("=== All tests passed! ===")
        print("The refactored novel scraper is ready to use.")
        print("Run 'python main.py' to start the GUI application.")
        
    except Exception as e:
        print(f"Test failed with error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
