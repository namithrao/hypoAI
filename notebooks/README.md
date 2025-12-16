# Synthetic Data Generation Demo - Notebook Guide

This directory contains Jupyter notebooks demonstrating the synthetic data generation pipeline.

## 📓 Available Notebooks

### **`synthetic_data_demo.ipynb`** - Main Demo Notebook

**Full end-to-end demonstration** of generating synthetic health data for bone health research.

- **Hypothesis**: "Does low bone mineral density (BMD) predict fracture risk in adults over 50?"
- **Runtime**: 5-10 minutes
- **Complexity**: Complete pipeline (all 6 steps)

**What it demonstrates:**
1. ✅ Variable Mapping (BioBERT + LLM)
2. ✅ Distribution Learning (Bayesian integration)
3. ✅ Causal Structure (DAG construction)
4. ✅ Data Generation (Gaussian Copula)
5. ✅ Plausibility Validation (Medical rules + LLM)
6. ✅ Power Analysis (Sample size recommendations)

---

## 🚀 Quick Start

### **Option 1: Google Colab** (Recommended for beginners)

1. **Upload notebook to Colab**:
   - Go to [Google Colab](https://colab.research.google.com/)
   - Upload `synthetic_data_demo.ipynb`

2. **Mount Google Drive**:
   - Run Cell 3 to mount your drive
   - Ensure NHANES data is in `MyDrive/NHANES_Data/`

3. **Set API Key**:
   - Run Cell 4 and enter your Anthropic API key
   - Get your key from: https://console.anthropic.com/

4. **Run all cells**:
   - Click `Runtime` → `Run all`
   - Wait 5-10 minutes for completion

5. **Download results**:
   - Files will be saved in Colab workspace
   - Download: `synthetic_bone_health_n1000.csv`

### **Option 2: Local Jupyter**

1. **Install dependencies**:
   ```bash
   cd SynthAI/apps/backend
   pip install -r requirements.txt
   pip install jupyter
   ```

2. **Set up environment**:
   ```bash
   # From project root
   ./scripts/setup_environment.sh
   ```

3. **Set API key**:
   ```bash
   # In apps/backend/.env
   ANTHROPIC_API_KEY=your_api_key_here
   ```

4. **Start Jupyter**:
   ```bash
   cd notebooks
   jupyter notebook synthetic_data_demo.ipynb
   ```

5. **Run cells**:
   - Execute cells sequentially (Shift+Enter)
   - Or run all: `Cell` → `Run All`

---

## 📁 Required Data Files

### **NHANES Data**

**Location** (Colab):
```
/content/drive/MyDrive/NHANES_Data/
├── nhanes_output/
│   ├── nhanes_2009_2010_merged.csv  # Primary data file
│   └── (other cycles...)
└── nhanes_variable_metadata.csv
```

**Location** (Local):
```
SynthAI/data/
├── nhanes_output/
│   ├── nhanes_2009_2010_merged.csv
│   └── (other cycles...)
└── nhanes_variable_metadata.csv
```

**How to get NHANES data:**
1. Already downloaded locally? Use existing `data/nhanes_output/` files
2. Need to download? Run: `python data/nhanes_data_loader_all_years.py`
3. Using Google Drive? Upload files to the paths above

### **Mock Literature Output**

Already included in repo:
- `data/mock_literature_outputs/bone_health_hypothesis.json`

No action needed - this file is automatically used.

---

## 🔑 API Keys Required

### **Anthropic Claude API**

**Required for:**
- Variable mapping validation (LLM confirms BioBERT matches)
- Plausibility validation (LLM reviews synthetic data statistics)

**Get your key:**
1. Sign up at: https://console.anthropic.com/
2. Go to: Settings → API Keys
3. Create new key
4. Copy key (starts with `sk-ant-...`)

**Pricing:**
- Claude Sonnet: ~$3 per million input tokens
- Expected cost per run: **< $0.10**
- Demo uses ~20-30k tokens total

**Set key in notebook:**
- Cell 4 will prompt you to enter the key
- Or set environment variable: `ANTHROPIC_API_KEY`

---

## 📊 Expected Outputs

### **1. Synthetic Dataset**
- **File**: `synthetic_bone_health_n1000.csv`
- **Size**: ~100-200 KB
- **Format**: CSV with 1000 rows × 7 columns

**Columns:**
- `bone_mineral_density` (g/cm²)
- `age` (years)
- `sex` (categorical)
- `weight` (kg)
- `calcium_intake` (mg/day)
- `vitamin_d` (ng/mL)
- `fracture_history` (binary)

### **2. Metadata JSON**
- **File**: `synthetic_bone_health_metadata.json`
- **Contains**:
  - Generation config
  - Variable mappings (literature → NHANES)
  - Learned distributions
  - Causal DAG structure
  - Validation results
  - Power analysis summary

### **3. Visualizations**

Generated in notebook:
- Correlation heatmap
- Power curves (correlation tests)
- Distribution comparisons

---

## 🐛 Troubleshooting

### **Common Issues**

#### **1. "NHANES data not found"**
```
❌ NHANES data directory not found
```

**Solution:**
- Check data path in Cell 3
- Ensure files are uploaded to Google Drive (Colab)
- Or verify local path: `SynthAI/data/nhanes_output/`

#### **2. "Import error: No module named 'synthai_backend'"**
```
ImportError: No module named 'synthai_backend'
```

**Solution:**
- Run Cell 1 to install dependencies
- Or manually: `pip install -r apps/backend/requirements.txt`

#### **3. "API key invalid"**
```
AuthenticationError: Invalid API key
```

**Solution:**
- Check API key starts with `sk-ant-`
- Verify key is active at: https://console.anthropic.com/
- Re-enter in Cell 4

#### **4. "BioBERT model download fails"**
```
OSError: Can't load tokenizer for 'dmis-lab/biobert-v1.1'
```

**Solution:**
- Check internet connection
- Model will auto-download (~400MB) on first run
- Cached at: `~/.cache/huggingface/transformers/`

#### **5. "Variable mapping failed"**
```
ValueError: None of the requested variables found in NHANES data
```

**Solution:**
- Check `nhanes_variable_metadata.csv` exists
- Verify it contains columns: `variable_name`, `variable_description`
- Create symlink: `ln -s nhanes_2017_2018_variables.csv nhanes_variable_metadata.csv`

#### **6. "Kernel died / Out of memory"**
```
RuntimeError: CUDA out of memory
```

**Solution:**
- BioBERT runs on CPU by default (no GPU needed)
- If on Colab, restart runtime: `Runtime` → `Restart runtime`
- Close other notebooks to free memory

---

## 💡 Tips & Best Practices

### **For Google Colab Users**

1. **Use T4 GPU** (optional, faster BioBERT):
   - `Runtime` → `Change runtime type` → `T4 GPU`
   - Free tier includes limited GPU hours

2. **Save outputs to Drive**:
   ```python
   # In Cell 17, change output path
   output_path = '/content/drive/MyDrive/synthetic_data_results/synthetic_bone_health_n1000.csv'
   ```

3. **Avoid session timeout**:
   - Run cells within 90 minutes
   - Or install Colab extension to keep session alive

### **For Local Users**

1. **Use virtual environment**:
   ```bash
   python -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Cache BioBERT model**:
   - First run downloads model (~400MB)
   - Cached for future runs
   - Location: `~/.cache/huggingface/`

3. **Increase sample size** (for research):
   ```python
   # In Cell 10, change sample_size
   request = SyntheticDataRequest(
       sample_size=5000,  # Increase from 1000
       ...
   )
   ```

---

## 📚 Additional Resources

### **Documentation**
- [Synthesis Module README](../apps/backend/synthai_backend/synthesis/README.md) - Technical deep-dive
- [QUICKSTART_DEMO.md](../QUICKSTART_DEMO.md) - Step-by-step setup guide
- [ARCHITECTURE.md](../ARCHITECTURE.md) - Overall system architecture

### **Key Concepts**
- **Gaussian Copula**: Separates marginal distributions from correlations
- **Bayesian Integration**: Combines literature priors with NHANES data
- **BioBERT**: Medical language model for variable matching
- **Power Analysis**: Determines required sample size for hypothesis testing

### **Research Papers**
- Patki et al. (2016). *The Synthetic Data Vault*. IEEE DSAA.
- Nelsen, R. B. (2006). *An Introduction to Copulas*. Springer.
- Pearl, J. (2009). *Causality: Models, Reasoning, and Inference*. Cambridge.

---

## 🤝 Getting Help

**If you encounter issues:**

1. **Check error message** carefully
2. **Review troubleshooting section** above
3. **Check GitHub issues**: https://github.com/your-username/SynthAI/issues
4. **Create new issue** with:
   - Full error traceback
   - Cell number where error occurred
   - Python version (`python --version`)
   - OS (Windows/Mac/Linux)

---

## 🔄 Next Steps

After running the demo successfully:

1. **Experiment with parameters**:
   - Try different sample sizes (100, 500, 5000)
   - Adjust Bayesian prior weight (30% literature → 50% literature)
   - Use different NHANES cycles

2. **Test other hypotheses**:
   - CRP & cardiovascular disease
   - Metabolic syndrome & diabetes
   - Create your own mock literature JSON

3. **Integrate real Literature Agent**:
   - Replace mock JSON with actual PubMed search
   - See: `apps/backend/synthai_backend/agents/literature_discovery_agent_v2.py`

4. **Compare with real NHANES data**:
   - Load actual NHANES data
   - Compare distributions (KS test)
   - Validate correlation preservation

5. **Use synthetic data for research**:
   - Hypothesis testing
   - Power calculations
   - Study design planning

---

## 📝 License

See [LICENSE](../LICENSE) for licensing information.
