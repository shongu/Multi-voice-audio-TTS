"""
Configuration management for novel scraper.
Handles site-specific selectors and scraping parameters.
"""

from dataclasses import dataclass
from typing import Dict, Optional, List
import logging

logger = logging.getLogger(__name__)


@dataclass
class SiteConfig:
    """Configuration for a specific novel website."""
    domain: str
    chapters_selector: str
    title_selector: str
    content_selector: str
    requires_js: bool = False
    custom_headers: Optional[Dict[str, str]] = None
    rate_limit_delay: float = 1.0  # Delay between requests in seconds
    max_retries: int = 3
    
    def validate(self) -> bool:
        """Validate that all required selectors are provided."""
        if not all([self.chapters_selector, self.title_selector, self.content_selector]):
            logger.error(f"Invalid config for {self.domain}: missing selectors")
            return False
        return True
    
    def get_headers(self) -> Dict[str, str]:
        """Get headers for requests, including custom ones if specified."""
        default_headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        }
        
        if self.custom_headers:
            default_headers.update(self.custom_headers)
        
        return default_headers


class ConfigManager:
    """Manages site configurations and provides easy access."""
    
    def __init__(self):
        self._configs: Dict[str, SiteConfig] = {}
        self._load_default_configs()
    
    def _load_default_configs(self):
        """Load default site configurations."""
        default_configs = [
            SiteConfig(
                domain='boxnovel.com',
                chapters_selector='ul.main > li.wp-manga-chapter',
                title_selector='div.post-title > h1',
                content_selector='div.reading-content p',
                requires_js=True
            ),
            SiteConfig(
                domain='novelfull.com',
                chapters_selector='ul.list-chapter li',
                title_selector='h3.title',
                content_selector='div#chapter-content',
                requires_js=False
            ),
            SiteConfig(
                domain='readnovelfull.com',
                chapters_selector='ul.list-chapter li a',
                title_selector='h3.title',
                content_selector='div#chr-content',
                requires_js=False
            ),
            SiteConfig(
                domain='wuxiaworld.com',
                chapters_selector='ul.chapter-list li a',
                title_selector='h2.novel-title',
                content_selector='div.chapter-content',
                requires_js=True
            ),
            SiteConfig(
                domain='royalroad.com',
                chapters_selector='table#chapters tbody tr',
                title_selector='h1[property="name"]',
                content_selector='div.chapter-content',
                requires_js=True
            ),
            SiteConfig(
                domain='webnovel.com',
                chapters_selector='div.volume-item ul li a',
                title_selector='h2.book-name',
                content_selector='div.cha-words',
                requires_js=True
            ),
            SiteConfig(
                domain='lightnovelpub.com',
                chapters_selector='ul#chapter-list li',
                title_selector='h1.novel-title',
                content_selector='div#chapter-container',
                requires_js=False
            ),
            SiteConfig(
                domain='scribblehub.com',
                chapters_selector='div.toc_w a.toc_a',
                title_selector='div.fic_title',
                content_selector='div#chp_raw',
                requires_js=False
            ),
            SiteConfig(
                domain='novelupdates.com',
                chapters_selector='table#myTable tbody tr td a',
                title_selector='h4.seriestitle',
                content_selector='div.chapter p',
                requires_js=False,
                rate_limit_delay=2.0  # Be more respectful to aggregator
            ),
            SiteConfig(
                domain='novlove.com',
                chapters_selector='ul.list-chapter li a',
                title_selector='h1',
                content_selector='div.chapter-content, .chapter-text, .content, .text, .chapter-body, div[class*="content"]',
                requires_js=True,  # Enable JavaScript to load all chapters
                rate_limit_delay=2.0  # Slower rate for Selenium
            ),
        ]
        
        for config in default_configs:
            if config.validate():
                self._configs[config.domain] = config
            else:
                logger.warning(f"Skipping invalid config for {config.domain}")
    
    def get_config(self, domain: str) -> Optional[SiteConfig]:
        """Get configuration for a specific domain."""
        # Remove www. prefix if present
        clean_domain = domain.replace('www.', '')
        return self._configs.get(clean_domain)
    
    def get_supported_domains(self) -> List[str]:
        """Get list of all supported domains."""
        return list(self._configs.keys())
    
    def add_config(self, config: SiteConfig):
        """Add a new site configuration."""
        if config.validate():
            self._configs[config.domain] = config
            logger.info(f"Added configuration for {config.domain}")
        else:
            logger.error(f"Failed to add invalid configuration for {config.domain}")
    
    def is_supported(self, domain: str) -> bool:
        """Check if a domain is supported."""
        clean_domain = domain.replace('www.', '')
        return clean_domain in self._configs


# Global configuration manager instance
config_manager = ConfigManager()
