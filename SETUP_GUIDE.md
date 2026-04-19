# Setup & Distribution Guide

## For End Users - Quick Start

### 1. Install Python
- Download Python 3.8+ from python.org
- Add Python to PATH during installation

### 2. Install Dependencies
```bash
cd PSRLogAnalyzer
pip install -r requirements.txt
```

### 3. Run the Application
**Option A: GUI (Recommended)**
```bash
python gui.py
```

**Option B: Command Line**
```bash
python -m prod.core.processor --input-folder "C:\path\to\logs"
```

---

## For Developers - Distribution Preparation

### Files to Exclude from Distribution

The following files have been removed/cleaned and should NOT be included:

- ❌ `ALL_BUGFIXES.md` - Development documentation
- ❌ `BUGFIXES.md` - Old bug tracking
- ❌ `CHARTS_REMOVED.md` - Feature history
- ❌ `COMPLETION_SUMMARY.md` - Project notes
- ❌ `PROJECT_REFERENCE.md` - Internal reference
- ❌ `STRUCTURE.md` - Old structure documentation
- ❌ `__pycache__/` - Python cache directory
- ❌ `*.pyc` files - Compiled Python

### Files Included in Distribution

**Core Package:**
```
prod/
├── __init__.py                  # Package initialization
├── config.py                    # Configuration loader
├── config.json                  # Regex patterns (CUSTOMIZABLE)
├── utils.py                     # Helper functions
├── gui.py                       # GUI interface
├── core/
│   ├── __init__.py
│   ├── analyzer.py              # Analysis engine
│   └── processor.py             # CLI processor
└── export/
    ├── __init__.py
    ├── exporter.py              # Excel export
    ├── formatting.py            # Cell formatting
    └── charts.py                # Chart generation
```

**Documentation & Config:**
```
├── README.md                    # User documentation
├── requirements.txt             # Python dependencies
├── .gitignore                   # Git ignore rules
└── SETUP_GUIDE.md              # This file
```

### Creating a Distribution Package

#### Step 1: Clean the directory
```bash
# Remove development files
rm ALL_BUGFIXES.md BUGFIXES.md CHARTS_REMOVED.md
rm COMPLETION_SUMMARY.md PROJECT_REFERENCE.md STRUCTURE.md

# Remove Python cache
find . -type d -name __pycache__ -exec rm -rf {} +
find . -name "*.pyc" -delete
```

#### Step 2: Create archive
```bash
# Option A: ZIP (Windows-friendly)
Compress-Archive -Path prod -DestinationPath PSRLogAnalyzer-v2.0.zip

# Option B: TAR.GZ (Unix-friendly)
tar -czf PSRLogAnalyzer-v2.0.tar.gz prod/
```

#### Step 3: Verify contents
```
PSRLogAnalyzer-v2.0/
├── prod/
│   ├── config.{py,json}
│   ├── utils.py
│   ├── gui.py
│   ├── core/
│   ├── export/
│   ├── requirements.txt
│   └── README.md
```

### Sharing Instructions for Recipients

1. **Unzip/Extract** the package
2. **Install Python** 3.8 or higher
3. **Install dependencies**: `pip install -r requirements.txt`
4. **Read README.md** for usage instructions
5. **Run GUI** or **CLI** as documented

---

## Dependency Management

### requirements.txt Contents
```
pandas>=1.3.0           # Data manipulation & CSV reading
numpy>=1.21.0           # Numerical operations
xlsxwriter>=3.0.0       # Excel file creation
ttkbootstrap>=1.6.0     # Modern GUI theming
```

### Installation
```bash
# Install all at once
pip install -r requirements.txt

# Or install individually
pip install pandas numpy xlsxwriter ttkbootstrap
```

### Troubleshooting Dependency Issues

**Issue: "No module named pandas"**
```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

**Issue: xlsxwriter version conflict**
```bash
pip install --upgrade xlsxwriter
```

**Issue: ttkbootstrap not found**
```bash
pip install ttkbootstrap --upgrade
```

---

## Configuration Customization

### For New Log Formats

Edit `prod/config.json` to match your log messages:

1. **Identify your patterns** in the logs
2. **Test regex patterns** using: https://regex101.com
3. **Update config.json** with new patterns
4. **Test with sample logs** to verify

### Example: Customizing PLUGIN_START_REGEX

**Old pattern** (doesn't match your logs):
```json
"PLUGIN_START_REGEX": "^Started executing plug-in instance:\\s*\\[(\\d+)\\]:\\s*([A-Za-z0-9_]+)$"
```

**Your logs might have:**
```
[INFO] Plugin execution begun: ID=42, Name=MyPlugin
```

**New pattern:**
```json
"PLUGIN_START_REGEX": "Plugin execution begun: ID=(\\d+), Name=([A-Za-z0-9_]+)"
```

---

## Uninstall

To remove the application:

```bash
# Remove the folder
rmdir /s /q prod

# Or just delete the folder via File Explorer
```

To remove Python dependencies:
```bash
pip uninstall pandas numpy xlsxwriter ttkbootstrap
```

---

## Support

### Common Issues

| Issue | Solution |
|-------|----------|
| "Python not found" | Reinstall Python and ensure PATH is set |
| "Missing columns in CSV" | Check CSV has: RId, Timestamp, Level, Server, Message |
| "Excel file won't open" | Close any Excel files from the same location |
| "No procedures found" | Verify log format matches PROCEDURE_START_REGEX |

### Getting Help

1. Review **README.md** Troubleshooting section
2. Check that your **CSV format** is correct
3. Verify **config.json** patterns match your logs
4. Ensure **all dependencies** are installed

---

## Version History

- **v2.0** (Current Release)
  - Direct plugin execution support
  - Direct IBPL query analysis
  - Start/end time tracking
  - Auto-generated filenames
  - NaN/Inf value handling
  - Requirements.txt added
  - Comprehensive documentation

- **v1.0** (Previous Release)
  - Initial release
  - Procedure & plugin analysis
  - IBPL query extraction
  - Basic Excel export

---

Last Updated: April 2026
