"""
Distribution Learner - Learns statistical distributions from NHANES data.

Features:
- Fit marginal distributions (parametric or non-parametric KDE)
- Estimate correlation matrices
- Integrate literature priors using Bayesian approach
"""

import logging
from typing import List, Dict, Optional, Tuple, Any
import numpy as np
import pandas as pd
from scipy import stats
from scipy.stats import kstest, norm, lognorm, gamma, beta, expon
from sklearn.neighbors import KernelDensity

from ..models.synthesis_models import (
    LearnedDistribution,
    DistributionParameters,
    DistributionType,
    DataSource,
    CorrelationMatrix,
    DistributionLearningResult,
    NHANESVariableMapping,
)
from ..models.literature_models import TypicalRange

logger = logging.getLogger(__name__)


class DistributionLearner:
    """
    Learn statistical distributions from NHANES data with literature prior integration.

    Process:
    1. Load NHANES data for mapped variables
    2. Fit marginal distributions (try multiple parametric, choose best fit)
    3. Estimate correlation matrix
    4. Integrate literature priors (Bayesian posterior = prior × likelihood)
    """

    # Candidate distributions for continuous variables
    CONTINUOUS_DISTRIBUTIONS = [
        ('normal', stats.norm),
        ('lognormal', stats.lognorm),
        ('gamma', stats.gamma),
        ('beta', stats.beta),
        ('exponential', stats.expon),
    ]

    def __init__(
        self,
        min_samples: int = 30,
        use_kde_fallback: bool = True,
        correlation_method: str = "pearson"
    ):
        """
        Args:
            min_samples: Minimum samples required to fit distribution
            use_kde_fallback: Use KDE if parametric fitting fails
            correlation_method: Correlation method ('pearson' or 'spearman')
        """
        self.min_samples = min_samples
        self.use_kde_fallback = use_kde_fallback
        self.correlation_method = correlation_method

    def load_nhanes_data(
        self,
        data_path: str,
        variable_codes: List[str]
    ) -> pd.DataFrame:
        """
        Load NHANES data for specific variables.

        Args:
            data_path: Path to NHANES CSV file
            variable_codes: List of NHANES variable codes to load

        Returns:
            DataFrame with selected variables
        """
        logger.info(f"Loading NHANES data from {data_path}")
        df = pd.read_csv(data_path)

        # Select only requested variables (that exist in the data)
        available_vars = [var for var in variable_codes if var in df.columns]
        missing_vars = [var for var in variable_codes if var not in df.columns]

        if missing_vars:
            logger.warning(f"NHANES variables not found in data: {missing_vars}")

        if not available_vars:
            raise ValueError("None of the requested variables found in NHANES data")

        df_selected = df[available_vars].copy()
        logger.info(f"Loaded {len(df_selected)} rows × {len(available_vars)} variables")

        return df_selected

    def fit_continuous_distribution(
        self,
        data: np.ndarray,
        variable_name: str
    ) -> Tuple[DistributionType, DistributionParameters, Dict[str, float]]:
        """
        Fit parametric distribution to continuous data.

        Tries multiple distributions and selects best fit by Kolmogorov-Smirnov test.

        Args:
            data: 1D array of data values
            variable_name: Variable name (for logging)

        Returns:
            (distribution_type, parameters, goodness_of_fit_metrics)
        """
        # Remove NaN values
        data_clean = data[~np.isnan(data)]

        if len(data_clean) < self.min_samples:
            logger.warning(
                f"Insufficient data for '{variable_name}': {len(data_clean)} samples "
                f"(minimum {self.min_samples})"
            )
            # Fallback to empirical
            return self._fit_kde(data_clean, variable_name)

        best_dist = None
        best_params = None
        best_ks_stat = np.inf
        best_pvalue = 0.0

        # Try each distribution
        for dist_name, dist_class in self.CONTINUOUS_DISTRIBUTIONS:
            try:
                # Fit distribution
                if dist_name == 'beta':
                    # Beta requires data in [0, 1], so normalize
                    data_norm = (data_clean - data_clean.min()) / (data_clean.max() - data_clean.min() + 1e-10)
                    params = dist_class.fit(data_norm)
                else:
                    params = dist_class.fit(data_clean)

                # Kolmogorov-Smirnov test
                ks_stat, pvalue = kstest(data_clean, dist_class(*params).cdf)

                # Track best fit (lowest KS statistic, highest p-value)
                if ks_stat < best_ks_stat:
                    best_ks_stat = ks_stat
                    best_pvalue = pvalue
                    best_dist = dist_name
                    best_params = params

                logger.debug(
                    f"{variable_name}: {dist_name} fit - KS stat={ks_stat:.4f}, p-value={pvalue:.4f}"
                )

            except Exception as e:
                logger.debug(f"Failed to fit {dist_name} to '{variable_name}': {e}")
                continue

        # Check if best fit is acceptable (p-value > 0.05)
        if best_dist is None or best_pvalue < 0.05:
            if self.use_kde_fallback:
                logger.warning(
                    f"Parametric fit poor for '{variable_name}' (best p-value={best_pvalue:.4f}), "
                    f"using KDE"
                )
                return self._fit_kde(data_clean, variable_name)
            else:
                # Use best fit anyway
                logger.warning(
                    f"Parametric fit poor for '{variable_name}' but KDE disabled, "
                    f"using {best_dist} (p-value={best_pvalue:.4f})"
                )

        # Extract parameters
        dist_params = self._extract_distribution_params(
            best_dist,
            best_params,
            data_clean
        )

        logger.info(
            f"Fitted {best_dist} to '{variable_name}' (KS stat={best_ks_stat:.4f}, "
            f"p-value={best_pvalue:.4f})"
        )

        return (
            DistributionType(best_dist),
            dist_params,
            {"ks_statistic": best_ks_stat, "ks_pvalue": best_pvalue}
        )

    def _fit_kde(
        self,
        data: np.ndarray,
        variable_name: str
    ) -> Tuple[DistributionType, DistributionParameters, Dict[str, float]]:
        """
        Fit kernel density estimation (non-parametric).

        Args:
            data: 1D array of data values
            variable_name: Variable name (for logging)

        Returns:
            (DistributionType.EMPIRICAL, parameters, goodness_of_fit)
        """
        # Estimate bandwidth using Scott's rule
        bandwidth = 1.06 * np.std(data) * len(data) ** (-1/5)

        params = DistributionParameters(
            mean=float(np.mean(data)),
            std=float(np.std(data)),
            min=float(np.min(data)),
            max=float(np.max(data)),
            kde_bandwidth=bandwidth,
            sample_data=data.tolist()  # Store sample for later generation
        )

        logger.info(f"Fitted KDE to '{variable_name}' (bandwidth={bandwidth:.4f})")

        return (
            DistributionType.EMPIRICAL,
            params,
            {"method": "kde", "bandwidth": bandwidth}
        )

    def _extract_distribution_params(
        self,
        dist_name: str,
        fitted_params: Tuple,
        data: np.ndarray
    ) -> DistributionParameters:
        """
        Extract distribution parameters from scipy fit result.

        Args:
            dist_name: Distribution name
            fitted_params: Tuple of fitted parameters from scipy
            data: Original data (for mean, std, min, max)

        Returns:
            DistributionParameters object
        """
        params = DistributionParameters(
            mean=float(np.mean(data)),
            std=float(np.std(data)),
            min=float(np.min(data)),
            max=float(np.max(data))
        )

        if dist_name == 'normal':
            params.mu = fitted_params[0]
            params.sigma = fitted_params[1]

        elif dist_name == 'lognormal':
            params.sigma = fitted_params[0]  # shape
            params.mu = fitted_params[2]  # scale (log of median)

        elif dist_name == 'gamma':
            params.alpha = fitted_params[0]  # shape
            params.beta = 1.0 / fitted_params[2]  # rate = 1/scale

        elif dist_name == 'beta':
            params.alpha = fitted_params[0]
            params.beta = fitted_params[1]

        elif dist_name == 'exponential':
            params.lam = 1.0 / fitted_params[1]  # rate = 1/scale

        return params

    def fit_marginal_distributions(
        self,
        nhanes_data: pd.DataFrame,
        variable_mappings: List[NHANESVariableMapping]
    ) -> List[LearnedDistribution]:
        """
        Fit marginal distributions for all variables.

        Args:
            nhanes_data: NHANES data DataFrame
            variable_mappings: List of variable mappings

        Returns:
            List of LearnedDistribution objects
        """
        learned_dists = []

        for mapping in variable_mappings:
            nhanes_code = mapping.nhanes_code

            if nhanes_code not in nhanes_data.columns:
                logger.warning(f"Variable '{nhanes_code}' not in NHANES data, skipping")
                continue

            data = nhanes_data[nhanes_code].values

            # Fit distribution
            dist_type, params, gof = self.fit_continuous_distribution(
                data,
                mapping.literature_name
            )

            learned_dist = LearnedDistribution(
                variable=mapping.literature_name,
                distribution_type=dist_type,
                parameters=params,
                source=DataSource.NHANES,
                n_samples=int((~np.isnan(data)).sum()),
                goodness_of_fit=gof
            )

            learned_dists.append(learned_dist)

        logger.info(f"Fitted {len(learned_dists)} marginal distributions")
        return learned_dists

    def estimate_correlation_matrix(
        self,
        nhanes_data: pd.DataFrame,
        variable_mappings: List[NHANESVariableMapping]
    ) -> Optional[CorrelationMatrix]:
        """
        Estimate correlation matrix from NHANES data.

        Args:
            nhanes_data: NHANES data DataFrame
            variable_mappings: List of variable mappings

        Returns:
            CorrelationMatrix object or None if insufficient data
        """
        # Get NHANES codes
        nhanes_codes = [m.nhanes_code for m in variable_mappings if m.nhanes_code in nhanes_data.columns]
        literature_names = [
            m.literature_name for m in variable_mappings if m.nhanes_code in nhanes_data.columns
        ]

        if len(nhanes_codes) < 2:
            logger.warning("Need at least 2 variables for correlation matrix")
            return None

        # Select data and drop rows with any NaN
        df_subset = nhanes_data[nhanes_codes].dropna()

        if len(df_subset) < self.min_samples:
            logger.warning(
                f"Insufficient complete cases for correlation: {len(df_subset)} "
                f"(minimum {self.min_samples})"
            )
            return None

        # Compute correlation matrix
        if self.correlation_method == "pearson":
            corr_matrix = df_subset.corr(method='pearson').values
        elif self.correlation_method == "spearman":
            corr_matrix = df_subset.corr(method='spearman').values
        else:
            raise ValueError(f"Unknown correlation method: {self.correlation_method}")

        logger.info(
            f"Estimated {self.correlation_method} correlation matrix from "
            f"{len(df_subset)} complete cases"
        )

        return CorrelationMatrix(
            variables=literature_names,
            matrix=corr_matrix.tolist(),
            method=self.correlation_method,
            source=DataSource.NHANES,
            n_samples=len(df_subset)
        )

    def integrate_literature_prior(
        self,
        nhanes_dist: LearnedDistribution,
        literature_range: Optional[TypicalRange],
        prior_weight: float = 0.3
    ) -> LearnedDistribution:
        """
        Integrate literature prior with NHANES likelihood using Bayesian approach.

        Simplified Bayesian update:
        - Prior: Normal(mean=literature_mean, std=literature_sd)
        - Likelihood: Learned distribution from NHANES
        - Posterior: Weighted combination

        Args:
            nhanes_dist: Distribution learned from NHANES data
            literature_range: Typical range from literature
            prior_weight: Weight for literature prior (0=ignore, 1=only prior)

        Returns:
            Updated LearnedDistribution with integrated parameters
        """
        if literature_range is None or (literature_range.mean is None and literature_range.sd is None):
            # No prior information, return NHANES distribution as-is
            logger.debug(f"No literature prior for '{nhanes_dist.variable}', using NHANES only")
            return nhanes_dist

        # Extract NHANES parameters
        nhanes_mean = nhanes_dist.parameters.mean
        nhanes_std = nhanes_dist.parameters.std

        if nhanes_mean is None or nhanes_std is None:
            logger.warning(f"Cannot integrate prior for '{nhanes_dist.variable}': missing NHANES stats")
            return nhanes_dist

        # Extract literature parameters
        lit_mean = literature_range.mean if literature_range.mean is not None else nhanes_mean
        lit_std = literature_range.sd if literature_range.sd is not None else nhanes_std

        # Bayesian update (simple weighted average for demonstration)
        # Posterior mean = (w_prior * prior_mean + w_likelihood * likelihood_mean) / (w_prior + w_likelihood)
        # For normal-normal conjugate: precision-weighted average
        prior_precision = 1.0 / (lit_std ** 2 + 1e-10)
        likelihood_precision = 1.0 / (nhanes_std ** 2 + 1e-10)

        # Adjust by prior_weight
        adjusted_prior_precision = prior_precision * prior_weight
        adjusted_likelihood_precision = likelihood_precision * (1 - prior_weight)

        posterior_precision = adjusted_prior_precision + adjusted_likelihood_precision
        posterior_std = np.sqrt(1.0 / posterior_precision)

        posterior_mean = (
            adjusted_prior_precision * lit_mean +
            adjusted_likelihood_precision * nhanes_mean
        ) / posterior_precision

        # Update parameters
        updated_params = nhanes_dist.parameters.model_copy()
        updated_params.mean = float(posterior_mean)
        updated_params.std = float(posterior_std)

        # Update distribution-specific parameters if applicable
        if nhanes_dist.distribution_type == DistributionType.NORMAL:
            updated_params.mu = float(posterior_mean)
            updated_params.sigma = float(posterior_std)

        elif nhanes_dist.distribution_type == DistributionType.LOGNORMAL:
            # Convert mean/std to lognormal parameters
            # For lognormal: mean = exp(mu + sigma^2/2), var = exp(2*mu + sigma^2)*(exp(sigma^2)-1)
            # Approximate: use method of moments
            cv = posterior_std / (posterior_mean + 1e-10)  # Coefficient of variation
            updated_params.sigma = np.sqrt(np.log(1 + cv ** 2))
            updated_params.mu = np.log(posterior_mean) - 0.5 * updated_params.sigma ** 2

        logger.info(
            f"Integrated prior for '{nhanes_dist.variable}': "
            f"mean {nhanes_mean:.2f}→{posterior_mean:.2f}, "
            f"std {nhanes_std:.2f}→{posterior_std:.2f}"
        )

        return LearnedDistribution(
            variable=nhanes_dist.variable,
            distribution_type=nhanes_dist.distribution_type,
            parameters=updated_params,
            source=DataSource.BAYESIAN_POSTERIOR,
            n_samples=nhanes_dist.n_samples,
            goodness_of_fit=nhanes_dist.goodness_of_fit
        )

    def learn_distributions(
        self,
        nhanes_data: pd.DataFrame,
        variable_mappings: List[NHANESVariableMapping],
        literature_priors: Optional[Dict[str, TypicalRange]] = None,
        prior_weight: float = 0.3
    ) -> DistributionLearningResult:
        """
        Complete distribution learning pipeline.

        Args:
            nhanes_data: NHANES data DataFrame
            variable_mappings: Variable mappings (literature → NHANES)
            literature_priors: Dict mapping literature variable name → TypicalRange
            prior_weight: Weight for literature priors (0-1)

        Returns:
            DistributionLearningResult with marginals, correlations, metadata
        """
        logger.info("Starting distribution learning...")
        warnings = []

        # Fit marginal distributions from NHANES
        marginal_dists = self.fit_marginal_distributions(nhanes_data, variable_mappings)

        if not marginal_dists:
            return DistributionLearningResult(
                success=False,
                marginal_distributions=[],
                correlation_matrix=None,
                warnings=["Failed to fit any marginal distributions"],
                metadata={}
            )

        # Integrate literature priors if provided
        if literature_priors and prior_weight > 0:
            logger.info(f"Integrating literature priors (weight={prior_weight})")
            integrated_dists = []
            for dist in marginal_dists:
                prior = literature_priors.get(dist.variable)
                integrated_dist = self.integrate_literature_prior(dist, prior, prior_weight)
                integrated_dists.append(integrated_dist)
            marginal_dists = integrated_dists

        # Estimate correlation matrix
        corr_matrix = self.estimate_correlation_matrix(nhanes_data, variable_mappings)

        if corr_matrix is None:
            warnings.append("Could not estimate correlation matrix")

        result = DistributionLearningResult(
            success=True,
            marginal_distributions=marginal_dists,
            correlation_matrix=corr_matrix,
            warnings=warnings,
            metadata={
                "prior_weight": prior_weight,
                "correlation_method": self.correlation_method,
                "n_variables": len(marginal_dists)
            }
        )

        logger.info(f"Distribution learning complete: {len(marginal_dists)} distributions learned")
        return result
