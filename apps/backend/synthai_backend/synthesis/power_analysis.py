"""
Power Analyzer - Statistical power analysis for synthetic data.

Features:
- Power calculations for correlation tests
- Power for regression models
- Power curves at different sample sizes
- Visualization of results
"""

import logging
from typing import List, Dict, Optional, Tuple
import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.stats.power as smp
import matplotlib
matplotlib.use('Agg')  # Non-interactive backend
import matplotlib.pyplot as plt
import io
import base64

from ..models.synthesis_models import (
    CorrelationPowerResult,
    RegressionPowerResult,
    PowerAnalysisResult,
)
from ..models.literature_models import Relationship, RelationshipType

logger = logging.getLogger(__name__)


class PowerAnalyzer:
    """
    Compute statistical power for hypothesis tests at different sample sizes.

    Power = P(reject H0 | H1 is true)
    = Probability of detecting an effect when it exists
    """

    def __init__(self, alpha: float = 0.05):
        """
        Args:
            alpha: Significance level (default 0.05)
        """
        self.alpha = alpha

    def power_for_correlation(
        self,
        expected_r: float,
        sample_size: int,
        alternative: str = 'two-sided'
    ) -> float:
        """
        Compute power for correlation test.

        Args:
            expected_r: Expected correlation coefficient
            sample_size: Sample size
            alternative: Test type ('two-sided', 'larger', 'smaller')

        Returns:
            Statistical power (0-1)
        """
        if sample_size < 4:
            return 0.0

        # Fisher's z-transformation
        z = 0.5 * np.log((1 + expected_r) / (1 - expected_r + 1e-10))

        # Standard error
        se = 1.0 / np.sqrt(sample_size - 3)

        # Critical value for given alpha
        if alternative == 'two-sided':
            z_crit = stats.norm.ppf(1 - self.alpha / 2)
        else:
            z_crit = stats.norm.ppf(1 - self.alpha)

        # Power = P(|Z| > z_crit | true correlation = r)
        # Non-centrality parameter
        ncp = abs(z) / se

        # Power calculation
        if alternative == 'two-sided':
            power = stats.norm.cdf(-z_crit + ncp) + stats.norm.cdf(-z_crit - ncp)
        else:
            power = 1 - stats.norm.cdf(z_crit - ncp)

        return float(np.clip(power, 0.0, 1.0))

    def power_for_regression(
        self,
        n_predictors: int,
        expected_r_squared: float,
        sample_size: int
    ) -> float:
        """
        Compute power for F-test in linear regression.

        Args:
            n_predictors: Number of predictor variables
            expected_r_squared: Expected R-squared value
            sample_size: Sample size

        Returns:
            Statistical power (0-1)
        """
        if sample_size <= n_predictors + 1:
            return 0.0

        # Effect size (Cohen's f²)
        f_squared = expected_r_squared / (1 - expected_r_squared + 1e-10)

        # Degrees of freedom
        df_num = n_predictors
        df_denom = sample_size - n_predictors - 1

        # Non-centrality parameter
        ncp = f_squared * sample_size

        # Critical F value
        f_crit = stats.f.ppf(1 - self.alpha, df_num, df_denom)

        # Power = P(F > f_crit | H1 is true)
        # Using non-central F distribution
        power = 1 - stats.ncf.cdf(f_crit, df_num, df_denom, ncp)

        return float(np.clip(power, 0.0, 1.0))

    def analyze_correlation_power(
        self,
        var1: str,
        var2: str,
        expected_correlation: float,
        sample_sizes: List[int]
    ) -> CorrelationPowerResult:
        """
        Analyze power for correlation test across sample sizes.

        Args:
            var1: First variable name
            var2: Second variable name
            expected_correlation: Expected correlation coefficient
            sample_sizes: List of sample sizes to evaluate

        Returns:
            CorrelationPowerResult with power at each sample size
        """
        logger.info(
            f"Computing correlation power for {var1} ~ {var2} "
            f"(expected r={expected_correlation:.2f})"
        )

        power_values = []
        for n in sample_sizes:
            power = self.power_for_correlation(expected_correlation, n)
            power_values.append(power)

        return CorrelationPowerResult(
            var1=var1,
            var2=var2,
            expected_correlation=expected_correlation,
            sample_sizes=sample_sizes,
            power_values=power_values,
            alpha=self.alpha
        )

    def analyze_regression_power(
        self,
        outcome: str,
        predictors: List[str],
        expected_r_squared: float,
        sample_sizes: List[int]
    ) -> RegressionPowerResult:
        """
        Analyze power for regression test across sample sizes.

        Args:
            outcome: Outcome variable name
            predictors: List of predictor variable names
            expected_r_squared: Expected R-squared value
            sample_sizes: List of sample sizes to evaluate

        Returns:
            RegressionPowerResult with power at each sample size
        """
        logger.info(
            f"Computing regression power for {outcome} ~ {'+'.join(predictors)} "
            f"(expected R²={expected_r_squared:.2f})"
        )

        power_values = []
        for n in sample_sizes:
            power = self.power_for_regression(len(predictors), expected_r_squared, n)
            power_values.append(power)

        return RegressionPowerResult(
            outcome=outcome,
            predictors=predictors,
            expected_r_squared=expected_r_squared,
            sample_sizes=sample_sizes,
            power_values=power_values,
            alpha=self.alpha
        )

    def run_power_analysis(
        self,
        relationships: List[Relationship],
        outcome_variable: Optional[str] = None,
        sample_sizes: Optional[List[int]] = None
    ) -> PowerAnalysisResult:
        """
        Run complete power analysis for all relationships.

        Args:
            relationships: List of relationships from literature
            outcome_variable: Main outcome variable (for regression)
            sample_sizes: Sample sizes to evaluate (default: [50, 100, 500, 1000, 5000])

        Returns:
            PowerAnalysisResult with all power calculations
        """
        if sample_sizes is None:
            sample_sizes = [50, 100, 500, 1000, 5000]

        logger.info(f"Running power analysis for {len(relationships)} relationships...")

        correlation_tests = []
        regression_tests = []

        # Extract correlation relationships
        for rel in relationships:
            if rel.type == RelationshipType.CORRELATION and rel.effect_size:
                # Assume effect_size.value is correlation coefficient
                corr_power = self.analyze_correlation_power(
                    rel.var1,
                    rel.var2,
                    rel.effect_size.value,
                    sample_sizes
                )
                correlation_tests.append(corr_power)

        # Regression power analysis (if outcome specified)
        if outcome_variable:
            # Find all predictors of the outcome
            predictors = []
            for rel in relationships:
                if rel.var2 == outcome_variable and rel.var1 != outcome_variable:
                    predictors.append(rel.var1)

            if predictors:
                # Estimate R² from individual correlations (rough approximation)
                # R² ≈ sum of squared correlations (assumes independence)
                r_squared_estimate = 0.0
                for rel in relationships:
                    if rel.var2 == outcome_variable and rel.effect_size:
                        r_squared_estimate += rel.effect_size.value ** 2

                r_squared_estimate = min(r_squared_estimate, 0.95)  # Cap at 0.95

                reg_power = self.analyze_regression_power(
                    outcome_variable,
                    predictors,
                    r_squared_estimate,
                    sample_sizes
                )
                regression_tests.append(reg_power)

        # Determine recommended sample size (80% power threshold)
        recommended_n = self._find_recommended_sample_size(
            correlation_tests,
            regression_tests,
            target_power=0.8
        )

        # Create visualizations
        visualizations = self._create_visualizations(
            correlation_tests,
            regression_tests,
            sample_sizes
        )

        # Generate summary
        summary = self._generate_summary(
            correlation_tests,
            regression_tests,
            recommended_n
        )

        result = PowerAnalysisResult(
            sample_sizes_tested=sample_sizes,
            correlation_tests=correlation_tests,
            regression_tests=regression_tests,
            recommended_sample_size=recommended_n,
            visualizations=visualizations,
            summary=summary
        )

        logger.info(f"Power analysis complete. Recommended sample size: {recommended_n}")

        return result

    def _find_recommended_sample_size(
        self,
        correlation_tests: List[CorrelationPowerResult],
        regression_tests: List[RegressionPowerResult],
        target_power: float = 0.8
    ) -> Optional[int]:
        """
        Find minimum sample size for target power across all tests.

        Args:
            correlation_tests: List of correlation power results
            regression_tests: List of regression power results
            target_power: Target power (default 0.8)

        Returns:
            Recommended sample size, or None if target not achievable
        """
        all_sample_sizes = set()
        all_power_curves = []

        for test in correlation_tests:
            all_sample_sizes.update(test.sample_sizes)
            all_power_curves.append((test.sample_sizes, test.power_values))

        for test in regression_tests:
            all_sample_sizes.update(test.sample_sizes)
            all_power_curves.append((test.sample_sizes, test.power_values))

        if not all_power_curves:
            return None

        # Find minimum sample size where ALL tests have >= target_power
        sorted_sizes = sorted(all_sample_sizes)

        for n in sorted_sizes:
            all_meet_target = True

            for sample_sizes, power_values in all_power_curves:
                # Find power at this sample size
                if n in sample_sizes:
                    idx = sample_sizes.index(n)
                    power = power_values[idx]

                    if power < target_power:
                        all_meet_target = False
                        break

            if all_meet_target:
                return n

        # If no size meets target, return largest tested
        return max(sorted_sizes) if sorted_sizes else None

    def _create_visualizations(
        self,
        correlation_tests: List[CorrelationPowerResult],
        regression_tests: List[RegressionPowerResult],
        sample_sizes: List[int]
    ) -> Dict[str, str]:
        """
        Create power curve visualizations.

        Args:
            correlation_tests: Correlation power results
            regression_tests: Regression power results
            sample_sizes: Sample sizes

        Returns:
            Dict mapping plot name → base64 encoded image
        """
        visualizations = {}

        # Plot 1: Correlation power curves
        if correlation_tests:
            fig, ax = plt.subplots(figsize=(10, 6))

            for test in correlation_tests[:10]:  # Limit to 10 for readability
                ax.plot(
                    test.sample_sizes,
                    test.power_values,
                    marker='o',
                    label=f"{test.var1} ~ {test.var2} (r={test.expected_correlation:.2f})"
                )

            ax.axhline(y=0.8, color='red', linestyle='--', label='80% Power')
            ax.set_xlabel('Sample Size')
            ax.set_ylabel('Statistical Power')
            ax.set_title('Power Analysis for Correlation Tests')
            ax.legend(loc='lower right', fontsize=8)
            ax.grid(True, alpha=0.3)
            ax.set_ylim([0, 1.05])

            # Save to base64
            buffer = io.BytesIO()
            plt.savefig(buffer, format='png', dpi=100, bbox_inches='tight')
            buffer.seek(0)
            img_base64 = base64.b64encode(buffer.read()).decode('utf-8')
            visualizations['correlation_power_curves'] = img_base64
            plt.close(fig)

        # Plot 2: Regression power curves
        if regression_tests:
            fig, ax = plt.subplots(figsize=(10, 6))

            for test in regression_tests[:5]:  # Limit to 5
                ax.plot(
                    test.sample_sizes,
                    test.power_values,
                    marker='s',
                    label=f"{test.outcome} ~ {'+'.join(test.predictors[:3])}... (R²={test.expected_r_squared:.2f})"
                )

            ax.axhline(y=0.8, color='red', linestyle='--', label='80% Power')
            ax.set_xlabel('Sample Size')
            ax.set_ylabel('Statistical Power')
            ax.set_title('Power Analysis for Regression Tests')
            ax.legend(loc='lower right', fontsize=8)
            ax.grid(True, alpha=0.3)
            ax.set_ylim([0, 1.05])

            # Save to base64
            buffer = io.BytesIO()
            plt.savefig(buffer, format='png', dpi=100, bbox_inches='tight')
            buffer.seek(0)
            img_base64 = base64.b64encode(buffer.read()).decode('utf-8')
            visualizations['regression_power_curves'] = img_base64
            plt.close(fig)

        return visualizations

    def _generate_summary(
        self,
        correlation_tests: List[CorrelationPowerResult],
        regression_tests: List[RegressionPowerResult],
        recommended_n: Optional[int]
    ) -> str:
        """
        Generate text summary of power analysis.

        Args:
            correlation_tests: Correlation power results
            regression_tests: Regression power results
            recommended_n: Recommended sample size

        Returns:
            Summary text
        """
        lines = ["Power Analysis Summary", "=" * 50, ""]

        if recommended_n:
            lines.append(f"Recommended sample size: {recommended_n} (for 80% power)")
        else:
            lines.append("Could not determine recommended sample size for 80% power")

        lines.append("")
        lines.append(f"Correlation tests analyzed: {len(correlation_tests)}")
        lines.append(f"Regression tests analyzed: {len(regression_tests)}")

        # Highlight weakest effects
        if correlation_tests:
            weakest = min(correlation_tests, key=lambda t: abs(t.expected_correlation))
            lines.append("")
            lines.append(f"Weakest correlation: {weakest.var1} ~ {weakest.var2} (r={weakest.expected_correlation:.2f})")
            # Power at recommended size
            if recommended_n and recommended_n in weakest.sample_sizes:
                idx = weakest.sample_sizes.index(recommended_n)
                power = weakest.power_values[idx]
                lines.append(f"  Power at n={recommended_n}: {power:.1%}")

        return "\n".join(lines)
