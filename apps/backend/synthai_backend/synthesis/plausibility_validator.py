"""
Plausibility Validator - Validate medical plausibility of synthetic data.

Features:
- Hard-coded medical plausibility rules
- LLM-assisted validation for edge cases
- Rejection sampling for invalid samples
- Batch validation for efficiency
"""

import logging
from typing import List, Dict, Optional, Tuple, Any
import numpy as np
import pandas as pd
from anthropic import AsyncAnthropic
import json

from ..models.synthesis_models import (
    PlausibilityRule,
    PlausibilityValidationResult,
    ValidationStatus,
)

logger = logging.getLogger(__name__)


class PlausibilityValidator:
    """
    Validate medical plausibility of synthetic health data.

    Validation types:
    1. Derived variables (e.g., BMI = weight / height²)
    2. Range constraints (e.g., age > 0, glucose < 1000 mg/dL)
    3. Conditional constraints (e.g., if pregnant then female)
    4. Physiological constraints (e.g., HDL + LDL ≈ Total Cholesterol)
    """

    # Common medical variable patterns
    COMMON_VARIABLES = {
        'BMI': r'(?i)bmi|body.*mass.*index',
        'weight': r'(?i)weight|wt',
        'height': r'(?i)height|ht|stature',
        'age': r'(?i)age',
        'sex': r'(?i)sex|gender',
        'glucose': r'(?i)glucose|blood.*sugar',
        'cholesterol_total': r'(?i)total.*cholesterol|tchol',
        'cholesterol_hdl': r'(?i)hdl',
        'cholesterol_ldl': r'(?i)ldl',
        'crp': r'(?i)c.*reactive.*protein|crp',
        'systolic_bp': r'(?i)systolic|sbp',
        'diastolic_bp': r'(?i)diastolic|dbp',
    }

    def __init__(
        self,
        anthropic_client: Optional[AsyncAnthropic] = None,
        enable_llm_validation: bool = False
    ):
        """
        Args:
            anthropic_client: Claude API client for LLM validation (optional)
            enable_llm_validation: Whether to use LLM for validation
        """
        self.anthropic = anthropic_client
        self.enable_llm_validation = enable_llm_validation and anthropic_client is not None
        self.claude_model = "claude-3-5-sonnet-20250219"

        # Plausibility rules
        self.rules: List[PlausibilityRule] = []
        self._initialize_rules()

    def _initialize_rules(self):
        """Initialize default medical plausibility rules."""

        # Rule 1: BMI = weight(kg) / height(m)²
        self.rules.append(PlausibilityRule(
            name="BMI_calculation",
            description="BMI must equal weight / (height^2)",
            rule_type="derived",
            variables_involved=["BMI", "weight", "height"],
            severity="warning"  # Warning because units might vary
        ))

        # Rule 2: Age range
        self.rules.append(PlausibilityRule(
            name="age_range",
            description="Age must be between 0 and 120 years",
            rule_type="range",
            variables_involved=["age"],
            severity="error"
        ))

        # Rule 3: Blood pressure ranges
        self.rules.append(PlausibilityRule(
            name="blood_pressure_range",
            description="Systolic BP > Diastolic BP, both in [50, 250] mmHg",
            rule_type="range",
            variables_involved=["systolic_bp", "diastolic_bp"],
            severity="error"
        ))

        # Rule 4: Glucose range
        self.rules.append(PlausibilityRule(
            name="glucose_range",
            description="Fasting glucose in [50, 500] mg/dL",
            rule_type="range",
            variables_involved=["glucose"],
            severity="warning"
        ))

        # Rule 5: Cholesterol consistency
        self.rules.append(PlausibilityRule(
            name="cholesterol_consistency",
            description="Total cholesterol ≈ HDL + LDL (within 20%)",
            rule_type="derived",
            variables_involved=["cholesterol_total", "cholesterol_hdl", "cholesterol_ldl"],
            severity="warning"
        ))

        # Rule 6: CRP range
        self.rules.append(PlausibilityRule(
            name="crp_range",
            description="CRP in [0.1, 100] mg/L",
            rule_type="range",
            variables_involved=["crp"],
            severity="warning"
        ))

    def _find_variable(self, df: pd.DataFrame, pattern_key: str) -> Optional[str]:
        """
        Find variable name in DataFrame that matches a pattern.

        Args:
            df: DataFrame to search
            pattern_key: Key in COMMON_VARIABLES dict

        Returns:
            Column name that matches, or None
        """
        import re

        pattern = self.COMMON_VARIABLES.get(pattern_key)
        if pattern is None:
            return None

        for col in df.columns:
            if re.search(pattern, col):
                return col

        return None

    def validate_sample(self, row: pd.Series, rule: PlausibilityRule) -> Tuple[bool, Optional[str]]:
        """
        Validate a single sample against a rule.

        Args:
            row: Sample data as pandas Series
            rule: Plausibility rule to check

        Returns:
            (is_valid, error_message) tuple
        """
        if rule.name == "BMI_calculation":
            bmi_col = self._find_variable(pd.DataFrame([row]), 'BMI')
            weight_col = self._find_variable(pd.DataFrame([row]), 'weight')
            height_col = self._find_variable(pd.DataFrame([row]), 'height')

            if bmi_col and weight_col and height_col:
                bmi = row[bmi_col]
                weight = row[weight_col]
                height = row[height_col]

                if pd.notna(bmi) and pd.notna(weight) and pd.notna(height):
                    # Assuming weight in kg, height in cm → convert to m
                    if height > 10:  # likely cm
                        height_m = height / 100
                    else:
                        height_m = height

                    calculated_bmi = weight / (height_m ** 2)

                    # Allow 10% tolerance
                    if abs(calculated_bmi - bmi) / (bmi + 1e-10) > 0.1:
                        return (False, f"BMI mismatch: calculated {calculated_bmi:.1f} vs reported {bmi:.1f}")

        elif rule.name == "age_range":
            age_col = self._find_variable(pd.DataFrame([row]), 'age')
            if age_col:
                age = row[age_col]
                if pd.notna(age) and (age < 0 or age > 120):
                    return (False, f"Age out of range: {age}")

        elif rule.name == "blood_pressure_range":
            sbp_col = self._find_variable(pd.DataFrame([row]), 'systolic_bp')
            dbp_col = self._find_variable(pd.DataFrame([row]), 'diastolic_bp')

            if sbp_col and dbp_col:
                sbp = row[sbp_col]
                dbp = row[dbp_col]

                if pd.notna(sbp) and pd.notna(dbp):
                    if sbp < 50 or sbp > 250:
                        return (False, f"Systolic BP out of range: {sbp}")
                    if dbp < 50 or dbp > 250:
                        return (False, f"Diastolic BP out of range: {dbp}")
                    if sbp <= dbp:
                        return (False, f"Systolic BP ({sbp}) must be > Diastolic BP ({dbp})")

        elif rule.name == "glucose_range":
            glucose_col = self._find_variable(pd.DataFrame([row]), 'glucose')
            if glucose_col:
                glucose = row[glucose_col]
                if pd.notna(glucose) and (glucose < 50 or glucose > 500):
                    return (False, f"Glucose out of plausible range: {glucose}")

        elif rule.name == "cholesterol_consistency":
            total_col = self._find_variable(pd.DataFrame([row]), 'cholesterol_total')
            hdl_col = self._find_variable(pd.DataFrame([row]), 'cholesterol_hdl')
            ldl_col = self._find_variable(pd.DataFrame([row]), 'cholesterol_ldl')

            if total_col and hdl_col and ldl_col:
                total = row[total_col]
                hdl = row[hdl_col]
                ldl = row[ldl_col]

                if pd.notna(total) and pd.notna(hdl) and pd.notna(ldl):
                    calculated_total = hdl + ldl
                    # Allow 20% tolerance
                    if abs(calculated_total - total) / (total + 1e-10) > 0.2:
                        return (False, f"Cholesterol inconsistency: HDL+LDL={calculated_total:.1f} vs Total={total:.1f}")

        elif rule.name == "crp_range":
            crp_col = self._find_variable(pd.DataFrame([row]), 'crp')
            if crp_col:
                crp = row[crp_col]
                if pd.notna(crp) and (crp < 0.1 or crp > 100):
                    return (False, f"CRP out of plausible range: {crp}")

        # If we reach here, validation passed
        return (True, None)

    def validate_batch(
        self,
        df: pd.DataFrame,
        use_llm: bool = False
    ) -> PlausibilityValidationResult:
        """
        Validate a batch of synthetic samples.

        Args:
            df: DataFrame of synthetic data
            use_llm: Whether to use LLM for validation (in addition to rules)

        Returns:
            PlausibilityValidationResult with validation statistics
        """
        logger.info(f"Validating {len(df)} samples against {len(self.rules)} rules...")

        n_samples = len(df)
        violations = []
        invalid_indices = set()

        # Check each rule
        for rule in self.rules:
            for idx, row in df.iterrows():
                is_valid, error_msg = self.validate_sample(row, rule)

                if not is_valid:
                    invalid_indices.add(idx)
                    violations.append({
                        "rule": rule.name,
                        "severity": rule.severity,
                        "sample_index": int(idx),
                        "message": error_msg
                    })

                    if rule.severity == "error":
                        logger.debug(f"Sample {idx} failed rule '{rule.name}': {error_msg}")

        n_valid = n_samples - len(invalid_indices)
        n_invalid = len(invalid_indices)
        acceptance_rate = n_valid / n_samples if n_samples > 0 else 0.0

        # Determine overall status
        error_violations = [v for v in violations if v["severity"] == "error"]
        if error_violations:
            status = ValidationStatus.INVALID
        elif violations:
            status = ValidationStatus.WARNING
        else:
            status = ValidationStatus.VALID

        logger.info(
            f"Validation complete: {n_valid}/{n_samples} valid ({acceptance_rate:.1%}), "
            f"{len(violations)} violations"
        )

        # LLM review (optional)
        llm_review = None
        if use_llm and self.enable_llm_validation:
            import asyncio
            llm_review = asyncio.run(self._llm_review_statistics(df, violations))

        return PlausibilityValidationResult(
            status=status,
            n_samples=n_samples,
            n_valid=n_valid,
            n_invalid=n_invalid,
            acceptance_rate=acceptance_rate,
            violations=violations,
            llm_review=llm_review
        )

    async def _llm_review_statistics(
        self,
        df: pd.DataFrame,
        violations: List[Dict[str, Any]]
    ) -> str:
        """
        Use LLM to review summary statistics and flag anomalies.

        Args:
            df: Synthetic data DataFrame
            violations: List of rule violations

        Returns:
            LLM's review as text
        """
        if not self.enable_llm_validation:
            return "LLM validation disabled"

        # Compute summary statistics
        summary_stats = df.describe().to_dict()

        # Construct prompt
        prompt = f"""You are a medical data quality expert. Review the following synthetic health data for plausibility issues.

**Dataset Summary Statistics**:
```
{json.dumps(summary_stats, indent=2)}
```

**Rule Violations** ({len(violations)} total):
{json.dumps(violations[:20], indent=2)}
{"... (truncated)" if len(violations) > 20 else ""}

**Task**:
1. Review the summary statistics for medical plausibility
2. Identify any concerning patterns or anomalies
3. Assess the severity of rule violations
4. Provide recommendations for improvement

**Output Format**:
- Overall assessment (PASS / CAUTION / FAIL)
- Key issues identified (if any)
- Recommendations (if any)

Keep response concise (max 200 words)."""

        try:
            response = await self.anthropic.messages.create(
                model=self.claude_model,
                max_tokens=1024,
                temperature=0.0,
                messages=[{"role": "user", "content": prompt}]
            )

            review_text = response.content[0].text.strip()
            logger.info(f"LLM review: {review_text[:100]}...")

            return review_text

        except Exception as e:
            logger.error(f"LLM review failed: {e}")
            return f"LLM review failed: {e}"

    def rejection_sampling(
        self,
        generator_func,
        target_n_samples: int,
        max_iterations: int = 10,
        min_acceptance_rate: float = 0.3
    ) -> Tuple[pd.DataFrame, PlausibilityValidationResult]:
        """
        Generate samples with rejection sampling until target is reached.

        Args:
            generator_func: Function that generates DataFrame of samples
            target_n_samples: Target number of valid samples
            max_iterations: Maximum iterations before giving up
            min_acceptance_rate: Minimum acceptance rate required

        Returns:
            (valid_samples_df, validation_result) tuple
        """
        logger.info(f"Starting rejection sampling (target={target_n_samples} samples)...")

        valid_samples = []
        iteration = 0

        while len(valid_samples) < target_n_samples and iteration < max_iterations:
            iteration += 1

            # Generate batch (overgenerate to account for rejections)
            batch_size = int((target_n_samples - len(valid_samples)) * 1.5) + 100
            logger.info(f"Iteration {iteration}: Generating {batch_size} samples...")

            df_batch = generator_func(batch_size)

            # Validate batch
            validation_result = self.validate_batch(df_batch, use_llm=False)

            # Check acceptance rate
            if validation_result.acceptance_rate < min_acceptance_rate:
                logger.warning(
                    f"Low acceptance rate ({validation_result.acceptance_rate:.1%}) in iteration {iteration}"
                )

            # Collect valid samples
            invalid_indices = set([v["sample_index"] for v in validation_result.violations if v["severity"] == "error"])
            valid_indices = [i for i in df_batch.index if i not in invalid_indices]

            df_valid = df_batch.loc[valid_indices]
            valid_samples.append(df_valid)

            logger.info(
                f"Iteration {iteration}: {len(df_valid)} valid samples "
                f"({len(valid_samples) if len(valid_samples) > 0 else 0} total so far)"
            )

        # Concatenate all valid samples
        if valid_samples:
            df_final = pd.concat(valid_samples, ignore_index=True)
            df_final = df_final.head(target_n_samples)  # Trim to exact target

            # Final validation
            final_validation = self.validate_batch(df_final, use_llm=self.enable_llm_validation)

            logger.info(
                f"Rejection sampling complete: {len(df_final)} valid samples in {iteration} iterations"
            )

            return df_final, final_validation
        else:
            logger.error("Failed to generate any valid samples")
            return pd.DataFrame(), PlausibilityValidationResult(
                status=ValidationStatus.INVALID,
                n_samples=0,
                n_valid=0,
                n_invalid=0,
                acceptance_rate=0.0,
                violations=[],
                llm_review="No valid samples generated"
            )
