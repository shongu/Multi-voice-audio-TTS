# Novel Scraper v2.0

A modern, efficient novel scraper with improved architecture, better performance, and enhanced user experience.

## 🚀 Key Improvements

### Performance Enhancements
- **Dual scraping methods**: Uses `requests` for static sites, `Selenium` only when needed
- **Concurrent downloading**: Downloads multiple chapters simultaneously
- **Connection pooling**: Reuses HTTP connections for better performance
- **Rate limiting**: Respectful scraping with configurable delays

### Architecture Improvements
- **Modular design**: Separated into focused modules (config, scraper, gui, utils)
- **Proper error handling**: Comprehensive error handling with user-friendly messages
- **Thread-safe GUI**: Safe communication between background threads and GUI
- **Configuration management**: Easy to add new sites and modify settings

### User Experience
- **Modern GUI**: Clean, dark-themed interface using CustomTkinter
- **Progress tracking**: Real-time progress updates during downloads
- **Better feedback**: Clear status messages and error reporting
- **Settings dialog**: View supported sites and configuration

## 📁 Project Structure

```
Learning-Python/
├── main.py              # Application entry point
├── gui.py               # GUI components and threading
├── scraper.py           # Core scraping logic
├── config.py            # Site configurations
├── utils.py             # Utility functions
├── requirements.txt     # Dependencies
├── README.md           # This file
└── logs/               # Log files (created automatically)
```

## 🛠️ Installation

1. **Install Python 3.8+** (if not already installed)

2. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Run the application**:
   ```bash
   python main.py
   ```

## 🎯 Usage

1. **Enter URL**: Paste the table of contents URL of a novel
2. **Fetch Chapters**: Click "Fetch Chapters" to discover available chapters
3. **Download**: Click "Download Novel" to save the complete novel as a text file

## 🌐 Supported Sites

- boxnovel.com
- novelfull.com
- readnovelfull.com
- wuxiaworld.com
- royalroad.com
- webnovel.com
- lightnovelpub.com
- scribblehub.com
- novelupdates.com

## ⚡ Performance Comparison

| Feature | Old Version | New Version |
|---------|-------------|-------------|
| Static sites | Selenium (slow) | Requests (fast) |
| Download speed | Sequential | Concurrent (3x faster) |
| Memory usage | High (browser) | Low (HTTP only) |
| Error handling | Basic | Comprehensive |
| Threading | Unsafe | Thread-safe |

## 🔧 Configuration

### Adding New Sites

Edit `config.py` to add new site configurations:

```python
SiteConfig(
    domain='newsite.com',
    chapters_selector='ul.chapter-list li a',
    title_selector='h1.novel-title',
    content_selector='div.chapter-content',
    requires_js=False,  # Set to True if site needs JavaScript
    rate_limit_delay=1.0  # Delay between requests
)
```

### Customizing Behavior

- **Concurrent downloads**: Modify `max_concurrent` in `AsyncNovelDownloader`
- **Rate limiting**: Adjust `rate_limit_delay` in site configurations
- **Retry attempts**: Change `max_retries` in `RequestScraper`

## 🐛 Troubleshooting

### Common Issues

1. **"Site not supported"**: The site isn't in the configuration. Add it to `config.py`
2. **"Failed to download"**: Check internet connection and try again
3. **"Browser automation failed"**: Chrome driver issue. The app will auto-download it
4. **Slow downloads**: Some sites are naturally slow. The app includes rate limiting

### Logs

Check `logs/novel_scraper.log` for detailed error information.

## 🔒 Legal Notice

This tool is for personal use only. Please respect website terms of service and copyright laws. The authors are not responsible for any misuse of this software.

## 📝 Changelog

### v2.0.0
- Complete rewrite with modular architecture
- Added concurrent downloading
- Improved error handling and user feedback
- Modern GUI with CustomTkinter
- Better performance for static sites
- Thread-safe operations
- Comprehensive logging

### v1.0.0 (Original)
- Basic Selenium-based scraping
- Simple GUI with Tkinter
- Sequential downloading
- Limited error handling

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Test thoroughly
5. Submit a pull request

## 📄 License

This project is for educational purposes. Use responsibly and in accordance with applicable laws and website terms of service.
