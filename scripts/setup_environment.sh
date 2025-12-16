#!/bin/bash
# Environment Setup Script for Synthetic Data Generation Demo
#
# This script sets up the environment for running the synthetic data generation demo.
# It installs dependencies, downloads models, and verifies data files.

set -e  # Exit on error

echo "🚀 Setting up Synthetic Data Generation environment..."
echo ""

# Colors for output
GREEN='\033[0.32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Get script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

echo "📁 Project root: $PROJECT_ROOT"
echo ""

# Step 1: Check Python version
echo "🐍 Checking Python version..."
PYTHON_VERSION=$(python3 --version 2>&1 | awk '{print $2}')
REQUIRED_VERSION="3.11"

if [[ "$(printf '%s\n' "$REQUIRED_VERSION" "$PYTHON_VERSION" | sort -V | head -n1)" != "$REQUIRED_VERSION" ]]; then
    echo -e "${RED}❌ Python $REQUIRED_VERSION or higher required. Found: $PYTHON_VERSION${NC}"
    exit 1
fi
echo -e "${GREEN}✅ Python $PYTHON_VERSION${NC}"
echo ""

# Step 2: Check/create virtual environment
echo "🔧 Checking virtual environment..."
VENV_PATH="$PROJECT_ROOT/apps/backend/venv"

if [ ! -d "$VENV_PATH" ]; then
    echo -e "${YELLOW}⚠️  Virtual environment not found. Creating...${NC}"
    cd "$PROJECT_ROOT/apps/backend"
    python3 -m venv venv
    echo -e "${GREEN}✅ Virtual environment created${NC}"
else
    echo -e "${GREEN}✅ Virtual environment exists${NC}"
fi
echo ""

# Step 3: Activate virtual environment
echo "🔌 Activating virtual environment..."
source "$VENV_PATH/bin/activate"
echo -e "${GREEN}✅ Virtual environment activated${NC}"
echo ""

# Step 4: Install/update dependencies
echo "📦 Installing Python dependencies..."
cd "$PROJECT_ROOT/apps/backend"
pip install --upgrade pip -q
pip install -r requirements.txt -q
echo -e "${GREEN}✅ Dependencies installed${NC}"
echo ""

# Step 5: Check BioBERT model cache
echo "🤖 Checking BioBERT model..."
TRANSFORMERS_CACHE="${HOME}/.cache/huggingface/transformers"
BIOBERT_MODEL="dmis-lab/biobert-v1.1"

if [ -d "$TRANSFORMERS_CACHE" ] && ls "$TRANSFORMERS_CACHE" | grep -q "biobert"; then
    echo -e "${GREEN}✅ BioBERT model cached${NC}"
else
    echo -e "${YELLOW}⚠️  BioBERT model not cached. Will download on first run (~400MB)${NC}"
fi
echo ""

# Step 6: Verify NHANES data files
echo "📊 Checking NHANES data files..."
DATA_DIR="$PROJECT_ROOT/data"
METADATA_FILE="$DATA_DIR/nhanes_variable_metadata.csv"
OUTPUT_DIR="$DATA_DIR/nhanes_output"

if [ -f "$METADATA_FILE" ]; then
    echo -e "${GREEN}✅ Variable metadata file found${NC}"
else
    echo -e "${RED}❌ Variable metadata file missing: $METADATA_FILE${NC}"
    echo -e "${YELLOW}   Creating symlink from nhanes_2017_2018_variables.csv...${NC}"
    cd "$DATA_DIR"
    ln -sf nhanes_2017_2018_variables.csv nhanes_variable_metadata.csv
    echo -e "${GREEN}✅ Symlink created${NC}"
fi

if [ -d "$OUTPUT_DIR" ]; then
    NUM_FILES=$(ls -1 "$OUTPUT_DIR"/*.csv 2>/dev/null | wc -l)
    echo -e "${GREEN}✅ NHANES output directory found ($NUM_FILES CSV files)${NC}"

    # List available cycles
    echo "   Available cycles:"
    for file in "$OUTPUT_DIR"/nhanes_*_merged.csv; do
        if [ -f "$file" ]; then
            filename=$(basename "$file")
            cycle=$(echo "$filename" | sed 's/nhanes_//;s/_merged\.csv//' | sed 's/_/-/')
            size=$(ls -lh "$file" | awk '{print $5}')
            echo "     - $cycle ($size)"
        fi
    done
else
    echo -e "${YELLOW}⚠️  NHANES output directory not found${NC}"
    echo -e "${YELLOW}   Expected: $OUTPUT_DIR${NC}"
    echo -e "${YELLOW}   Please ensure NHANES data is available in Google Drive${NC}"
fi
echo ""

# Step 7: Create mock data directory
echo "📁 Setting up mock data directory..."
MOCK_DIR="$DATA_DIR/mock_literature_outputs"
mkdir -p "$MOCK_DIR"
echo -e "${GREEN}✅ Mock data directory created${NC}"
echo ""

# Step 8: Verify API keys
echo "🔑 Checking API keys..."
ENV_FILE="$PROJECT_ROOT/apps/backend/.env"

if [ -f "$ENV_FILE" ]; then
    if grep -q "ANTHROPIC_API_KEY" "$ENV_FILE"; then
        echo -e "${GREEN}✅ Anthropic API key configured${NC}"
    else
        echo -e "${YELLOW}⚠️  Anthropic API key not found in .env${NC}"
        echo -e "${YELLOW}   Add: ANTHROPIC_API_KEY=your_key_here${NC}"
    fi
else
    echo -e "${YELLOW}⚠️  .env file not found${NC}"
    echo -e "${YELLOW}   Creating template...${NC}"
    cat > "$ENV_FILE" << 'EOF'
# API Keys
ANTHROPIC_API_KEY=your_anthropic_api_key_here
NCBI_API_KEY=your_ncbi_api_key_here_optional

# NHANES Configuration
NHANES_DATA_DIR=../../data/nhanes_output
NHANES_METADATA_PATH=../../data/nhanes_variable_metadata.csv
EOF
    echo -e "${GREEN}✅ .env template created${NC}"
    echo -e "${YELLOW}   Please add your API keys to: $ENV_FILE${NC}"
fi
echo ""

# Step 9: Run quick test
echo "🧪 Running quick import test..."
python3 -c "
try:
    import anthropic
    import torch
    import transformers
    import pandas as pd
    import numpy as np
    import scipy
    import statsmodels
    import networkx as nx
    import matplotlib
    print('✅ All modules imported successfully')
except ImportError as e:
    print(f'❌ Import error: {e}')
    exit(1)
" || {
    echo -e "${RED}❌ Import test failed${NC}"
    echo -e "${YELLOW}   Try: pip install -r requirements.txt${NC}"
    exit 1
}
echo ""

# Summary
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo -e "${GREEN}✨ Environment setup complete!${NC}"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "📝 Next steps:"
echo "   1. Activate venv: source apps/backend/venv/bin/activate"
echo "   2. Set API keys in: apps/backend/.env"
echo "   3. Upload notebook to Google Colab"
echo "   4. Mount Google Drive with NHANES data"
echo "   5. Run the demo notebook!"
echo ""
echo "📚 Documentation:"
echo "   - Demo notebook: notebooks/synthetic_data_demo.ipynb"
echo "   - Quick start: QUICKSTART_DEMO.md"
echo "   - Synthesis docs: apps/backend/synthai_backend/synthesis/README.md"
echo ""
