# 🚀 Quick Start Guide: Synthetic Data Generation Demo

This guide will help you run the **bone health synthetic data demo** in under 10 minutes.

---

## ⚡ Fastest Path: Google Colab (5 minutes)

### **Step 1: Get your Claude API key** (1 minute)

1. Go to https://console.anthropic.com/
2. Sign in or create account
3. Navigate to: **Settings** → **API Keys**
4. Click **Create Key**
5. Copy your key (starts with `sk-ant-...`)
6. **Save it** - you'll need this in Step 4

### **Step 2: Upload NHANES data to Google Drive** (2 minutes)

**If you already have NHANES data locally:**

1. Open Google Drive
2. Create folder: `NHANES_Data`
3. Inside, create: `nhanes_output/`
4. Upload your local files:
   - From: `SynthAI/data/nhanes_output/nhanes_2009_2010_merged.csv`
   - To: `MyDrive/NHANES_Data/nhanes_output/`
5. Upload metadata:
   - From: `SynthAI/data/nhanes_2017_2018_variables.csv`
   - To: `MyDrive/NHANES_Data/nhanes_variable_metadata.csv`

**Don't have NHANES data?**
- See [Alternative: Download NHANES](#alternative-download-nhanes-data) below

### **Step 3: Upload notebook to Colab** (30 seconds)

1. Go to https://colab.research.google.com/
2. Click: **File** → **Upload notebook**
3. Upload: `SynthAI/notebooks/synthetic_data_demo.ipynb`

### **Step 4: Run the demo** (2-5 minutes)

1. **Mount Google Drive**:
   - Run Cell 3
   - Click "Connect to Google Drive"
   - Allow access

2. **Enter API key**:
   - Run Cell 4
   - Paste your Claude API key
   - Press Enter

3. **Run all cells**:
   - Click: **Runtime** → **Run all**
   - Wait 5-10 minutes

4. **Download results**:
   - After completion, find files in Colab file browser (left sidebar):
     - `synthetic_bone_health_n1000.csv` (synthetic data)
     - `synthetic_bone_health_metadata.json` (metadata)
   - Right-click → Download

### **✅ Done!**

You've successfully generated synthetic bone health data!

---

## 💻 Alternative: Run Locally (10 minutes)

### **Prerequisites**
- Python 3.11+
- Git
- ~1GB disk space

### **Step 1: Clone repository** (1 minute)

```bash
git clone https://github.com/your-username/SynthAI.git
cd SynthAI
```

### **Step 2: Run setup script** (3 minutes)

```bash
# Make script executable
chmod +x scripts/setup_environment.sh

# Run setup (installs dependencies, checks data files)
./scripts/setup_environment.sh
```

This will:
- ✅ Create virtual environment
- ✅ Install Python dependencies
- ✅ Check NHANES data files
- ✅ Create `.env` template

### **Step 3: Set API key** (30 seconds)

```bash
# Edit .env file
nano apps/backend/.env

# Add your key:
ANTHROPIC_API_KEY=sk-ant-your-key-here

# Save and exit (Ctrl+X, Y, Enter)
```

### **Step 4: Start Jupyter** (1 minute)

```bash
# Activate virtual environment
source apps/backend/venv/bin/activate

# Install Jupyter (if not installed)
pip install jupyter

# Start Jupyter
cd notebooks
jupyter notebook synthetic_data_demo.ipynb
```

This will open the notebook in your browser.

### **Step 5: Run notebook** (5 minutes)

1. In Jupyter, click **Cell** → **Run All**
2. Wait 5-10 minutes for completion
3. Results saved to `notebooks/`:
   - `synthetic_bone_health_n1000.csv`
   - `synthetic_bone_health_metadata.json`

### **✅ Done!**

---

## 📊 Alternative: Download NHANES Data

If you don't have NHANES data locally:

### **Option A: Download specific cycle** (faster)

```bash
cd SynthAI/data

# Download 2009-2010 cycle only (needed for demo)
python nhanes_data_loader_all_years.py --cycles 2009-2010 --output-dir ./nhanes_output
```

Wait ~5-10 minutes for download (file is ~39MB).

### **Option B: Download all cycles** (comprehensive)

```bash
# Download all available cycles (1999-2018)
python nhanes_data_loader_all_years.py --cycles all --output-dir ./nhanes_output
```

Wait ~30-60 minutes (files total ~1.2GB).

### **Option C: Use pre-downloaded files**

If you have the files from Google Drive mentioned in your original message, just ensure they're in the right location:

```bash
SynthAI/data/nhanes_output/nhanes_2009_2010_merged.csv
```

---

## 🐛 Troubleshooting

### **"NHANES data not found"**

**Problem**: Notebook can't find NHANES data files.

**Solution (Colab)**:
```python
# In Cell 3, update paths to match your Google Drive:
NHANES_DATA_DIR = '/content/drive/MyDrive/YOUR_FOLDER/nhanes_output'
```

**Solution (Local)**:
```bash
# Check if files exist
ls data/nhanes_output/

# If empty, download:
python data/nhanes_data_loader_all_years.py --cycles 2009-2010
```

### **"Import error: No module named 'synthai_backend'"**

**Solution (Colab)**:
- Re-run Cell 1 to install dependencies

**Solution (Local)**:
```bash
cd apps/backend
pip install -r requirements.txt
```

### **"API key invalid"**

**Solution**:
1. Verify key starts with `sk-ant-`
2. Check key is active at: https://console.anthropic.com/settings/api-keys
3. Re-enter key in Cell 4

### **"BioBERT model download timeout"**

**Solution**:
- Check internet connection
- Model downloads ~400MB on first run
- Retry if timeout occurs
- Or manually download:
  ```bash
  python -c "from transformers import AutoModel; AutoModel.from_pretrained('dmis-lab/biobert-v1.1')"
  ```

---

## 📖 What the Demo Does

The notebook demonstrates a **6-step pipeline**:

### **Step 1: Variable Mapping** 🔍
- Maps literature names like "bone_mineral_density" to NHANES codes "DXXFNBMD"
- Uses BioBERT (medical language model) for semantic matching
- Claude validates the best match

### **Step 2: Distribution Learning** 📊
- Fits statistical distributions to NHANES data
- Combines with literature priors using Bayesian methods
- 70% NHANES data + 30% literature expectations

### **Step 3: Causal Structure** 🕸️
- Builds a Directed Acyclic Graph (DAG) from variable relationships
- Orders variables causally: confounders → predictors → outcomes

### **Step 4: Data Generation** ⚙️
- Generates 1000 synthetic samples
- Uses **Gaussian Copula** method to preserve correlations
- Respects both marginal distributions AND dependencies

### **Step 5: Plausibility Validation** ✅
- Checks medical plausibility (BMI calculations, age ranges, etc.)
- Claude reviews summary statistics
- Rejection sampling removes invalid samples

### **Step 6: Power Analysis** 📈
- Calculates statistical power at different sample sizes
- Recommends minimum sample size for 80% power
- Shows power curves for hypothesis testing

---

## 🎯 Expected Results

After running the demo, you'll have:

✅ **Synthetic dataset**: 1000 realistic health records
✅ **Validated data**: 90%+ medically plausible
✅ **Preserved correlations**: Within 0.1 of literature expectations
✅ **Power analysis**: Sample size recommendations

**Example output**:
```
Variables: 7 (BMD, age, sex, weight, calcium, vitamin D, fracture history)
Samples: 1000
Acceptance rate: 94.3%
Recommended sample size: 500 (for 80% power)
Execution time: 6.2 seconds
```

---

## 🔄 Next Steps

### **1. Customize the hypothesis**

Create your own mock literature JSON:
```bash
# Copy template
cp data/mock_literature_outputs/bone_health_hypothesis.json \
   data/mock_literature_outputs/my_hypothesis.json

# Edit with your variables and correlations
nano data/mock_literature_outputs/my_hypothesis.json

# Update notebook Cell 6 to use your file
```

### **2. Try different sample sizes**

In Cell 10, change:
```python
sample_size=5000,  # Instead of 1000
```

### **3. Use different NHANES cycles**

```python
nhanes_cycle="2007-2008",  # Instead of 2009-2010
```

### **4. Adjust Bayesian prior weight**

In `apps/backend/synthai_backend/synthesis/distribution_learner.py:285`:
```python
prior_weight=0.5  # More weight to literature (default: 0.3)
```

### **5. Integrate real Literature Agent**

Replace mock JSON with actual PubMed search:
- Use `literature_discovery_agent_v2.py`
- Searches PubMed for real papers
- Extracts variables/correlations automatically

---

## 💰 Cost Estimate

**API Usage** (per demo run):
- Claude API calls: ~3-5 requests
- Tokens used: ~20,000-30,000 total
- Estimated cost: **$0.05 - $0.10**

**Breakdown**:
- Variable mapping validation: 1-2 calls (~5k tokens)
- Plausibility validation: 1 call (~10k tokens)
- Total cost at $3/million tokens: < $0.10

**BioBERT**: Free (runs locally, no API)

---

## 📚 Learn More

- **Technical details**: [apps/backend/synthai_backend/synthesis/README.md](apps/backend/synthai_backend/synthesis/README.md)
- **Notebook guide**: [notebooks/README.md](notebooks/README.md)
- **Architecture**: [ARCHITECTURE.md](ARCHITECTURE.md)

---

## 🤝 Getting Help

**Issues?**
- Check [Troubleshooting](#troubleshooting) section above
- Review error message in notebook
- Create issue: https://github.com/your-username/SynthAI/issues

**Questions?**
- Review documentation links above
- Check inline comments in notebook
- Read synthesis module README

---

## 🎉 Congratulations!

You've successfully:
- ✅ Set up the synthetic data generation pipeline
- ✅ Generated realistic medical data
- ✅ Validated data quality
- ✅ Performed power analysis

**Now you can:**
- Use synthetic data for hypothesis testing
- Experiment with different hypotheses
- Integrate into your research workflow
- Build on the pipeline for your needs

Happy researching! 🔬
