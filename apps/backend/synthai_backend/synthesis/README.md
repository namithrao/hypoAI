# Synthetic Data Generation Model

## Overview

This synthetic data generation model creates realistic medical/health data by combining **literature-derived constraints** with **real NHANES data distributions** using a hybrid **LLM + statistical modeling** approach.

---

## 🎯 **How It Works: Complete Pipeline**

The model follows a **6-step pipeline** that transforms research hypotheses into statistically valid synthetic datasets:

```
Literature Agent Output
         ↓
[1] Variable Mapping (BioBERT + LLM)
         ↓
[2] Distribution Learning (Bayesian)
         ↓
[3] Causal Structure (DAG)
         ↓
[4] Data Generation (Gaussian Copula)
         ↓
[5] Plausibility Validation (Medical Rules + LLM)
         ↓
[6] Power Analysis (Statistical Tests)
         ↓
Synthetic Dataset + Metadata
```

---

## 📋 **Step-by-Step Explanation**

### **Step 1: Variable Mapping**
**File**: [`variable_mapper.py`](./variable_mapper.py)

**Problem**: Literature uses variable names like "CRP", "BMI", while NHANES uses codes like "LBXCRP", "BMXBMI".

**Solution**:
1. **BioBERT Embeddings**: Encode NHANES variable descriptions using BioBERT (medical language model)
2. **Semantic Matching**: Find top-k NHANES variables most similar to each literature variable (cosine similarity)
3. **LLM Validation**: Claude validates and selects best match

**Example**:
```python
Literature variable: "cholesterol"
  ↓ BioBERT similarity search
Top candidates:
  1. LBXTC (Total Cholesterol, mg/dL) - similarity: 0.92
  2. LBDHDD (HDL Cholesterol, mg/dL) - similarity: 0.78
  ↓ LLM validation
Selected: LBXTC ✓
```

**Output**: Mapping from literature names → NHANES codes

---

### **Step 2: Distribution Learning**
**File**: [`distribution_learner.py`](./distribution_learner.py)

**Problem**: Need realistic distributions that match both literature expectations and real-world data.

**Solution - Bayesian Prior Integration**:
1. **NHANES Likelihood**: Fit parametric distributions (Normal, LogNormal, Gamma, etc.) to NHANES data
2. **Literature Prior**: Use ranges/means from research papers as prior distribution
3. **Bayesian Posterior**: Combine using weighted average (default: 70% NHANES, 30% literature)

**Mathematical Formula**:
```
Posterior Mean = (w_prior × μ_literature + w_likelihood × μ_NHANES) / (w_prior + w_likelihood)

Posterior Variance = 1 / (w_prior/σ²_literature + w_likelihood/σ²_NHANES)
```

**Example**:
```python
Variable: CRP (C-reactive protein)

Literature Prior:
  - Mean: 2.5 mg/L
  - SD: 1.8 mg/L
  - Distribution: LogNormal

NHANES Data (n=5000):
  - Fitted Mean: 2.2 mg/L
  - Fitted SD: 2.1 mg/L
  - Best fit: LogNormal (KS p-value=0.23)

Bayesian Posterior (30% lit, 70% NHANES):
  - Mean: 2.29 mg/L
  - SD: 2.0 mg/L
  - Distribution: LogNormal
```

**Correlation Matrix**:
- Estimate Pearson/Spearman correlations from NHANES data
- Used later for multivariate generation

**Output**: Marginal distributions + correlation matrix

---

### **Step 3: Causal Structure**
**File**: [`causal_model.py`](./causal_model.py)

**Problem**: Variables aren't independent - there are causal relationships (e.g., BMI → Diabetes → CVD).

**Solution - DAG Construction**:
1. **Role-Based Hierarchy**: Order variables by role
   - Confounders (age, sex) → Predictors (BMI, smoking) → Mediators (inflammation) → Outcomes (CVD)
2. **Relationship Edges**: Add directed edges from literature relationships
3. **Acyclicity Check**: Ensure no cycles (if cycles exist, remove edges that violate role hierarchy)
4. **Topological Sort**: Generate variables in causal order

**Example**:
```
Variables:
  - age (confounder)
  - BMI (predictor)
  - CRP (mediator)
  - CVD (outcome)

DAG:
  age ──→ BMI ──→ CRP ──→ CVD
    └──────────→ CRP
    └──────────────────→ CVD

Topological Order: [age, BMI, CRP, CVD]
```

**Output**: Causal DAG with topological ordering

---

### **Step 4: Data Generation**
**File**: [`data_generator.py`](./data_generator.py)

**Problem**: Generate multivariate data that respects both marginal distributions AND correlations.

**Solution - Gaussian Copula Method**:

A **copula** is a function that separates marginal distributions from dependency structure. The **Gaussian Copula** assumes dependencies are multivariate normal.

**Algorithm**:
1. **Generate Correlated Normals**:
   ```python
   Z ~ MultivariateNormal(0, Correlation_Matrix)
   ```
   Use Cholesky decomposition: `Z = Z_independent @ L^T`

2. **Transform to Uniform [0,1]**:
   ```python
   U = Φ(Z)  # Normal CDF
   ```

3. **Transform to Target Marginals**:
   ```python
   X = F⁻¹(U)  # Inverse CDF of target distribution
   ```

**Example**:
```python
Variables: CRP, glucose
Correlation: ρ = 0.3

Step 1: Generate correlated standard normals
  Z_CRP, Z_glucose ~ N(0, 1) with corr(Z_CRP, Z_glucose) = 0.3

Step 2: Transform to uniform
  U_CRP = Φ(Z_CRP)
  U_glucose = Φ(Z_glucose)

Step 3: Transform to LogNormal (CRP) and Normal (glucose)
  CRP = LogNormal_inverse_CDF(U_CRP)
  Glucose = Normal_inverse_CDF(U_glucose)

Result: CRP and Glucose have correct marginals AND correlation ≈ 0.3 ✓
```

**Alternative Methods**:
- **Independent**: No correlations (for baseline comparison)
- **SEM (Structural Equation Model)**: Generate in topological order with conditional distributions

**Output**: Synthetic dataset (DataFrame)

---

### **Step 5: Plausibility Validation**
**File**: [`plausibility_validator.py`](./plausibility_validator.py)

**Problem**: Generated data might be statistically valid but medically implausible (e.g., BMI=50 with weight=60kg).

**Solution - Multi-Level Validation**:

**Level 1: Hard-Coded Medical Rules**
```python
Rules:
1. BMI = weight(kg) / height(m)²  [tolerance: 10%]
2. Age ∈ [0, 120] years
3. Systolic BP > Diastolic BP, both ∈ [50, 250] mmHg
4. Glucose ∈ [50, 500] mg/dL
5. Total Cholesterol ≈ HDL + LDL  [tolerance: 20%]
6. CRP ∈ [0.1, 100] mg/L
```

**Level 2: LLM Validation**
- Claude reviews summary statistics
- Flags anomalies or concerning patterns

**Rejection Sampling**:
```python
while n_valid_samples < target:
    1. Generate batch (oversample by 1.5x)
    2. Validate each sample
    3. Keep valid samples, reject invalid
    4. Repeat until target reached
```

**Example**:
```
Batch 1: Generated 1500 samples
  Validated: 1320 valid (88%)
  Violations:
    - 120 samples: Age out of range
    - 60 samples: BMI mismatch

Batch 2: Generated 500 samples
  Validated: 450 valid (90%)

Total: 1770 valid samples (keeping 1000)
```

**Output**: Validated synthetic data + violation report

---

### **Step 6: Power Analysis**
**File**: [`power_analysis.py`](./power_analysis.py)

**Problem**: How many samples do we need to detect expected effects?

**Solution - Statistical Power Calculations**:

**Power** = P(reject H₀ | H₁ is true) = Probability of detecting real effect

**For Correlation Tests**:
```python
Test: H₀: ρ = 0 vs H₁: ρ = 0.3

Power calculation (using Fisher's Z-transform):
  z = 0.5 × ln((1+r)/(1-r))
  SE = 1/√(n-3)
  Non-centrality parameter = z/SE
  Power = P(|Z| > z_crit | NCP)

Example:
  n=100:  Power = 0.57 (57% chance of detecting ρ=0.3)
  n=500:  Power = 0.96 (96% chance)
  n=1000: Power = 0.999 (essentially guaranteed)
```

**For Regression Tests**:
```python
Test: Y ~ X₁ + X₂ + X₃ (R² = 0.25)

F-test power calculation:
  Effect size f² = R²/(1-R²) = 0.33
  NCP = f² × n
  Power = P(F > F_crit | NCP)

Example:
  n=100:  Power = 0.82
  n=500:  Power = 1.00
```

**Recommendations**:
- Compute power curves for all expected relationships
- Find minimum sample size for 80% power across all tests

**Output**: Power analysis report + visualizations

---

## 🔧 **Technology Stack**

### **1. LLM Components**
- **Claude 3.5 Sonnet**: Variable mapping validation, plausibility review
- **BioBERT** (`dmis-lab/biobert-v1.1`): Semantic variable matching

### **2. Statistical Components**
- **scipy.stats**: Parametric distribution fitting (Normal, LogNormal, Gamma, Beta, Exponential)
- **numpy**: Matrix operations, Cholesky decomposition
- **statsmodels**: Power analysis calculations
- **sklearn**: KDE for empirical distributions, cosine similarity

### **3. Graph/Network**
- **networkx**: DAG construction, topological sort, cycle detection

### **4. Deep Learning (Future)**
- **TabDDPM**: Diffusion models for tabular data
- **CTGAN**: Conditional GAN for tabular data

---

## 📊 **Example End-to-End Use Case**

### **Research Hypothesis**:
> "Does elevated CRP predict cardiovascular events in adults with diabetes?"

### **Input from Literature Agent**:
```json
{
  "hypothesis": "Does elevated CRP predict cardiovascular events in adults with diabetes?",
  "variables": [
    {
      "name": "CRP",
      "type": "continuous",
      "distribution": "lognormal",
      "range": {"mean": 2.5, "sd": 1.8},
      "role": "predictor"
    },
    {
      "name": "age",
      "type": "continuous",
      "range": {"mean": 55, "sd": 12},
      "role": "confounder"
    },
    {
      "name": "BMI",
      "type": "continuous",
      "range": {"mean": 28, "sd": 5},
      "role": "confounder"
    },
    {
      "name": "diabetes",
      "type": "binary",
      "role": "confounder"
    },
    {
      "name": "CVD_events",
      "type": "binary",
      "role": "outcome"
    }
  ],
  "correlations": [
    {"var1": "CRP", "var2": "CVD_events", "correlation": 0.3},
    {"var1": "age", "var2": "CVD_events", "correlation": 0.25},
    {"var1": "BMI", "var2": "CRP", "correlation": 0.4}
  ]
}
```

### **Pipeline Execution**:

**[1] Variable Mapping**:
- CRP → LBXCRP (C-reactive protein)
- age → RIDAGEYR (Age in years)
- BMI → BMXBMI (Body Mass Index)
- diabetes → DIQ010 (Doctor told you have diabetes)
- CVD_events → MCQ160E (Ever told had heart attack)

**[2] Distribution Learning**:
```
CRP:     LogNormal(μ=0.85, σ=0.62)  [from NHANES + literature]
age:     Normal(μ=54.2, σ=11.8)
BMI:     Normal(μ=28.5, σ=6.1)
diabetes: Bernoulli(p=0.13)
CVD:     Bernoulli(p=0.08)

Correlation Matrix:
           CRP   age   BMI  diab   CVD
CRP      1.00  0.15  0.38  0.22  0.28
age      0.15  1.00  0.05  0.31  0.24
BMI      0.38  0.05  1.00  0.28  0.18
diabetes 0.22  0.31  0.28  1.00  0.26
CVD      0.28  0.24  0.18  0.26  1.00
```

**[3] Causal DAG**:
```
age ──→ diabetes ──→ CVD_events
BMI ──→ CRP ──────→ CVD_events
  └────→ diabetes
```

**[4] Data Generation** (n=1000):
- Generated 1200 samples (oversampling for rejection)
- Used Gaussian Copula with learned correlations

**[5] Validation**:
- 1050/1200 valid (87.5% acceptance rate)
- Violations: 150 samples with CRP > 100 mg/L (rejected)
- Final dataset: 1000 valid samples

**[6] Power Analysis**:
```
Correlation Test (CRP ~ CVD, r=0.3):
  n=100:  Power = 0.57
  n=500:  Power = 0.96
  n=1000: Power = 0.999 ✓

Regression (CVD ~ CRP + age + BMI + diabetes, R²=0.25):
  n=500:  Power = 0.88
  n=1000: Power = 0.99 ✓

Recommendation: n=500 for 80%+ power on all tests
```

### **Output**:
- ✅ Synthetic dataset: 1000 rows × 5 variables
- ✅ All medical plausibility rules satisfied
- ✅ Correlations match literature expectations
- ✅ 99% power to detect CRP-CVD association
- ✅ Ready for hypothesis testing / power demonstration

---

## 🚀 **How to Use**

### **1. Basic Usage**:
```python
from synthai_backend.agents.synthetic_data_agent import SyntheticDataAgent
from synthai_backend.models.synthesis_models import SyntheticDataRequest
from anthropic import AsyncAnthropic

# Initialize agent
anthropic_client = AsyncAnthropic(api_key="your-api-key")
agent = SyntheticDataAgent(
    anthropic_client=anthropic_client,
    nhanes_data_dir="./nhanes_output",
    nhanes_metadata_path="./nhanes_metadata.csv"
)

# Create request
request = SyntheticDataRequest(
    hypothesis="Does elevated CRP predict CVD in diabetics?",
    synthesis_input={...},  # From Literature Agent
    sample_size=1000,
    nhanes_cycle="2017-2018",
    run_power_analysis=True
)

# Generate synthetic data
result = await agent.generate_synthetic_data(request)

# Access results
if result.success:
    df = result.synthetic_data_result.to_dataframe()
    print(f"Generated {len(df)} synthetic samples")
    print(f"Power analysis: {result.power_analysis.summary}")
```

### **2. Via API Endpoint**:
```bash
curl -X POST http://localhost:8000/api/generate-synthetic-data \
  -H "Content-Type: application/json" \
  -d '{
    "hypothesis": "Does elevated CRP predict CVD?",
    "synthesis_input": {...},
    "sample_size": 1000,
    "run_power_analysis": true
  }'
```

---

## 📚 **Key Mathematical Concepts**

### **1. Gaussian Copula**
- **Copula**: Function that separates marginals from dependency
- **Theorem** (Sklar): Any multivariate distribution can be written as:
  ```
  F(x₁,...,xₙ) = C(F₁(x₁), ..., Fₙ(xₙ))
  ```
  Where C is the copula, F_i are marginal CDFs
- **Gaussian Copula**: Uses multivariate normal for dependency structure

### **2. Bayesian Prior Integration**
- **Prior**: Literature-derived distribution (before seeing data)
- **Likelihood**: Distribution from NHANES data
- **Posterior**: Updated belief after combining prior + likelihood
- **Conjugate Priors**: Normal-Normal conjugacy for closed-form updates

### **3. Rejection Sampling**
- **Accept-Reject**: Generate samples, keep only those that pass validation
- **Efficiency**: Acceptance rate = P(valid)
- **Trade-off**: Higher quality vs more computational cost

---

## 🔮 **Future Enhancements**

### **Phase 2 (Advanced Causal Models)**:
- **Structural Causal Models (SCMs)**: Full causal graphs with interventional distributions
- **Counterfactuals**: Generate "what-if" scenarios (e.g., "What if BMI was reduced by 5?")
- **Mediation Analysis**: Decompose total effects into direct/indirect

### **Phase 3 (Deep Learning)**:
- **TabDDPM**: Diffusion models for complex distributions
- **CTGAN**: Conditional GAN for high-fidelity generation
- **VAE**: Variational autoencoders for latent structure

### **Phase 4 (Graph Storage)**:
- **Neo4j Integration**: Store causal DAGs in graph database
- **Query Causal Paths**: Find all paths from exposure to outcome
- **Version Control**: Track model evolution over time

### **Phase 5 (Privacy)**:
- **Differential Privacy**: Add calibrated noise for privacy guarantees
- **Re-identification Risk**: Assess privacy risk of synthetic data
- **Utility-Privacy Trade-off**: Balance realism vs privacy

---

## 📖 **References**

1. **Copulas**:
   - Nelsen, R. B. (2006). *An Introduction to Copulas*. Springer.

2. **Synthetic Data**:
   - Patki et al. (2016). *The Synthetic Data Vault*. IEEE DSAA.

3. **Causal Inference**:
   - Pearl, J. (2009). *Causality: Models, Reasoning, and Inference*. Cambridge.

4. **Power Analysis**:
   - Cohen, J. (1988). *Statistical Power Analysis for the Behavioral Sciences*. Routledge.

5. **NHANES**:
   - CDC. *National Health and Nutrition Examination Survey*. https://www.cdc.gov/nchs/nhanes/

---

## 🤝 **Contributing**

See [CONTRIBUTING.md](../../../../CONTRIBUTING.md) for development guidelines.

## 📝 **License**

See [LICENSE](../../../../LICENSE) for licensing information.
