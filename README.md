# PSR Log Analyzer - Production Package

A high-performance analyzer for PSR (Performance Summary Report) logs that extracts and categorizes execution metrics from log files. Analyzes procedure execution, plugin performance, and IBPL query metrics with detailed lifecycle breakdowns.

**✨ Key Features:**
- ✅ Procedure-linked plugins and IBPLs analysis
- ✅ Direct plugin execution analysis (plugins outside procedures)
- ✅ Direct IBPL query analysis (IBPLs outside procedures)
- ✅ Lifecycle breakdown for each plugin (Read, Copy, Slicing, Execution, etc.)
- ✅ Query text extraction and invocation tracking
- ✅ Professional Excel reports with formatted tables and summaries
- ✅ GUI and CLI interfaces

---

## Installation

### Prerequisites
- Python 3.8 or higher
- pip package manager

### Setup

1. **Clone/Download the repository**
   ```bash
   cd prod
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Verify installation** (optional)
   ```bash
   python -c "import pandas, numpy, xlsxwriter, ttkbootstrap; print('✅ All dependencies installed')"
   ```

---

## Quick Start

### Option 1: GUI (Recommended for non-technical users)
```bash
python gui.py
```

**Steps:**
1. Click "Browse" to select your CSV logs folder
2. Output filename auto-generates as `Log_Analysis_Report_<FolderName>.xlsx`
3. Click "Start" to begin analysis
4. Monitor progress and view summary statistics
5. Excel report saves to your logs folder

### Option 2: Command Line
```bash
python -m prod.core.processor --input-folder "C:\path\to\logs"
```

Or specify custom output filename:
```bash
python -m prod.core.processor --input-folder "C:\path\to\logs" --output "MyReport.xlsx"
```

---

## What It Analyzes

### 1. **Procedure Metrics** 📊
For each procedure found in logs:
- **Procedure Start/End Time**: When procedure execution began/ended
- **Total Duration**: Complete execution time
- **Code Execution**: Time spent in procedure code
- **Plugin Time**: Total time plugins consumed
- **IBPL Time**: In-database processing duration
- **Incremental Plan Duration**: Query plan optimization time
- **Write to Disk**: Time to persist results

### 2. **Plugin Metrics** ⚙️

#### Linked to Procedures
- **Plugin Name** & **Instance ID**
- **Start/End Time**: Exact execution timestamps
- **Slice Mode**: Sliced vs Unsliced execution
- **Lifecycle Breakdown**:
  - Read from LS (Storage)
  - Copy to Spark
  - Pre-slicing overhead
  - Slicing operations
  - Pre-execution overhead
  - Actual execution
  - Post-execution overhead
  - Copy from Spark
  - Write to LS
- **Output Rows Processed**: Data volume metrics

#### Direct Plugins ✨ 
- Plugins executed **outside any procedure** context
- Same full lifecycle analysis as procedure-linked plugins
- Marked with `Procedure Name = None` for easy identification
- Enables tracking of standalone plugin executions

### 3. **IBPL Query Metrics** 🔍

#### Linked to Procedures
- **Query Text**: Full query scope extracted
- **Start/End Time**: Exact computation timestamps
- **Execution Phase**: "Procedure Code" or "Incremental"
- **Duration**: Computation time
- **Invocations**: Number of assignment invocations
- **Executions**: Number of assignment executions

#### Direct IBPL Queries ✨ 
- IBPL computations executed **outside any procedure** context
- Same full analysis as procedure-linked IBPLs
- Marked with `Phase = 'Direct'` for easy filtering
- Enables tracking of standalone query executions

---

## Output Files

### Excel Report Structure

Three worksheets are included:

#### 1. **Procedure Runtime Breakdown**
Shows aggregated metrics per procedure:
- Procedure name & timestamps
- Duration components (Code, IBPL, Plugin, Incremental, Write)
- Totals row with aggregated sums

#### 2. **Plugin Runtime Breakdown**
Detailed plugin lifecycle per instance:
- Procedure name (or blank for direct plugins)
- Plugin name & start/end times
- Lifecycle phases with individual timings
- Output rows processed
- Totals row

#### 3. **IBPL Queries**
All IBPL computations found:
- Procedure name (or blank for direct IBPLs)
- IBPL start/end timestamps
- Query text (full scope block)
- Execution phase (Procedure Code, Incremental, or Direct)
- Duration & invocation counts
- Totals row

### Default Naming
- **Location**: Same folder as input CSV files
- **Filename Format**: `Log_Analysis_Report_<FolderName>.xlsx`
- **Example**: 
  - Input: `C:\Logs\MyProject\*.csv`
  - Output: `C:\Logs\MyProject\Log_Analysis_Report_MyProject.xlsx`

---

## Architecture

### Core Components

| Module | Purpose |
|--------|---------|
| **core/analyzer.py** | Core analysis engine. Functions: `analyze_plugin_logs()`, `analyze_procedure_logs()`, `extract_ibpl_queries_from_segment()` |
| **core/processor.py** | CLI entrypoint. Discovers CSVs, orchestrates analysis, manages direct plugin/IBPL extraction |
| **export/exporter.py** | Excel export with formatting, value cleaning, totals aggregation |
| **export/formatting.py** | Cell formatting, colors, styles for professional output |
| **config.py** | Configuration loader for regex patterns |
| **config.json** | All regex patterns and feature flags (easily customizable) |
| **utils.py** | Helper functions: `search_regex()`, `pairwise_sum()` |
| **gui.py** | Tkinter GUI with threading for responsive interface |

### Analysis Pipeline

```
CSV Files
    ↓
validate_columns() → Check for RId, Timestamp, Level, Server, Message
    ↓
extract_procedures()
    ├─→ identify_procedures() via PROCEDURE_START/END regex
    │
    ├─→ For each procedure:
    │   ├─ analyze_procedure_logs()
    │   │   ├─ Find plugins (PLUGIN_START/END)
    │   │   ├─ analyze_plugin_logs() for each plugin
    │   │   └─ extract_ibpl_queries_from_segment()
    │   └─ Collect results
    │
    └─→ extract_direct_plugins() [NEW]
        └─ Find plugins OUTSIDE all procedures
        └─ Analyze with same lifecycle logic
    
    └─→ extract_direct_ibpls() [NEW]
        └─ Find IBPLs OUTSIDE all procedures
        └─ Analyze with same query extraction logic
    
    ↓
export_to_excel()
    └─ Create 3 worksheets with formatted tables
    └─ Add totals rows
    └─ Handle NaN/Inf values
```

---

## Configuration

### config.json - Customization

Edit regex patterns to match your log format:

```json
{
  "PROCEDURE_START_REGEX": "your_pattern",
  "PROCEDURE_END_REGEX": "your_pattern",
  "PLUGIN_START_REGEX": "your_pattern",
  "PLUGIN_END_REGEX": "your_pattern",
  "IBPL_STARTED_COMPUTATION_REGEX": "your_pattern",
  "IBPL_FINISHED_COMPUTATION_REGEX": "your_pattern",
  ...
  "DEFAULT_FLAGS": {
    "UNSLICED_FALLBACK": false,
    "LIST_MISSING": false
  }
}
```

### Key Regex Patterns

| Pattern | Captures | Example |
|---------|----------|---------|
| PROCEDURE_START_REGEX | Event ID, Procedure Name | `Query Received: {123.45}: exec procedure MyProc` |
| PLUGIN_START_REGEX | Instance ID, Plugin Name | `Started executing plug-in instance: [42]: MyPlugin` |
| IBPL_STARTED_COMPUTATION_REGEX | Computation ID | `Started computation [5]` |

---

## Data Requirements

### CSV Format
Your log files must contain these columns:
- **RId**: Request/Run ID (groups related log entries)
- **Timestamp**: Log entry timestamp
- **Level**: Log level (INFO, ERROR, etc.)
- **Server**: Server identifier
- **Message**: Log message text

### Example
```
RId,Timestamp,Level,Server,Message
123.45,2025-05-10 14:30:15,INFO,Server1,"Query Received: {123.45}: exec procedure MyProc..."
123.45,2025-05-10 14:30:18,INFO,Server1,"Started executing plug-in instance: [42]: MyPlugin"
```

---

## Troubleshooting

### Issue: "Missing required columns"
**Solution:** Ensure your CSV has columns: RId, Timestamp, Level, Server, Message

### Issue: "No procedures found"
**Solution:** Check that your log messages match the PROCEDURE_START_REGEX pattern in config.json

### Issue: "Excel file won't open / Permission denied"
**Solution:** 
- Close any Excel files already open at that location
- Ensure you have write permissions to the folder

### Issue: Plugin/IBPL data not appearing
**Solution:**
- Verify your log messages contain proper START/END markers
- Check config.json regex patterns match your logs
- Ensure log timestamps are properly formatted

---

## Performance Notes

- **Typical CSV file (100K log entries)**: ~10-30 seconds
- **Procedure identification**: O(n) single pass
- **Plugin extraction**: O(n) with instance matching
- **IBPL extraction**: O(n) with computation pairing
- **Excel export**: ~5-10 seconds per worksheet

---

## Repository Structure

```
prod/
  ├── __init__.py              # Package marker
  ├── __pycache__/             # [DO NOT INCLUDE IN DISTRIBUTION]
  ├── config.json              # Regex patterns & feature flags
  ├── config.py                # Config loader
  ├── utils.py                 # Helper functions
  ├── gui.py                   # Tkinter GUI
  ├── requirements.txt         # Python dependencies
  ├── README.md                # This file
  ├── core/
  │   ├── __init__.py
  │   ├── analyzer.py          # Core analysis engine
  │   └── processor.py         # CLI entrypoint
  └── export/
      ├── __init__.py
      ├── exporter.py          # Excel export
      ├── formatting.py        # Cell formatting & styles
      └── charts.py            # Chart utilities (optional)
```

---

## How to Share with Others

### Clean Distribution Package

Include these files only:
```
prod/
  ├── config.{py,json}
  ├── utils.py
  ├── gui.py
  ├── requirements.txt
  ├── README.md
  ├── core/{__init__,analyzer,processor}.py
  └── export/{__init__,exporter,formatting}.py
```

**Do NOT include:**
- `__pycache__/` directories
- `.pyc` files
- Old documentation (BUGFIXES.md, COMPLETION_SUMMARY.md, etc.)
- Development notes

### Distribution Steps

1. **Prepare clean folder:**
   ```bash
   rm -r __pycache__
   rm ALL_BUGFIXES.md BUGFIXES.md CHARTS_REMOVED.md
   rm COMPLETION_SUMMARY.md PROJECT_REFERENCE.md STRUCTURE.md
   ```

2. **Create distribution archive:**
   ```bash
   zip -r PSRLogAnalyzer.zip prod/
   ```

3. **Share & document:**
   - Include README.md with setup instructions
   - Include requirements.txt for easy dependency installation
   - Provide sample CSV if possible

---

## License & Support

This tool is designed for analyzing PSR logs for performance metrics extraction and visualization.

For issues or questions, refer to the README troubleshooting section or review the inline code comments.

---
