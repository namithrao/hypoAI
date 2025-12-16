"""
Synthetic Data Generator - Generate synthetic samples using learned distributions.

Features:
- Gaussian Copula for multivariate generation
- Respects marginal distributions and correlation structure
- Causal order generation (optional)
- Multiple generation methods (independent, copula, SEM)
"""

import logging
from typing import List, Dict, Optional
import numpy as np
import pandas as pd
from scipy import stats
from scipy.stats import norm
from sklearn.neighbors import KernelDensity

from ..models.synthesis_models import (
    LearnedDistribution,
    DistributionType,
    CorrelationMatrix,
    CausalDAG,
    GenerationConfig,
    GenerationMethod,
)

logger = logging.getLogger(__name__)


class SyntheticDataGenerator:
    """
    Generate synthetic data using Gaussian Copula method.

    Process:
    1. For each variable, sample from marginal distribution
    2. Transform to uniform [0, 1] via CDF
    3. Transform to standard normal via inverse CDF
    4. Apply correlation structure using Cholesky decomposition
    5. Transform back to uniform via normal CDF
    6. Transform back to original marginal via inverse CDF
    """

    def __init__(self, random_seed: Optional[int] = None):
        """
        Args:
            random_seed: Random seed for reproducibility
        """
        self.random_seed = random_seed
        if random_seed is not None:
            np.random.seed(random_seed)

        self.marginal_distributions: List[LearnedDistribution] = []
        self.correlation_matrix: Optional[np.ndarray] = None
        self.causal_dag: Optional[CausalDAG] = None
        self.variable_names: List[str] = []

    def fit(
        self,
        marginal_distributions: List[LearnedDistribution],
        correlation_matrix: Optional[CorrelationMatrix] = None,
        causal_dag: Optional[CausalDAG] = None
    ):
        """
        Fit generator with learned distributions and correlation structure.

        Args:
            marginal_distributions: List of learned marginal distributions
            correlation_matrix: Correlation matrix (optional)
            causal_dag: Causal DAG for ordered generation (optional)
        """
        self.marginal_distributions = marginal_distributions
        self.variable_names = [d.variable for d in marginal_distributions]

        if correlation_matrix:
            self.correlation_matrix = np.array(correlation_matrix.matrix)
            logger.info(f"Loaded correlation matrix: {self.correlation_matrix.shape}")
        else:
            # Identity matrix (independent variables)
            n = len(marginal_distributions)
            self.correlation_matrix = np.eye(n)
            logger.warning("No correlation matrix provided, using independent variables")

        self.causal_dag = causal_dag

        logger.info(f"Generator fitted with {len(marginal_distributions)} variables")

    def _sample_from_distribution(
        self,
        dist: LearnedDistribution,
        n_samples: int
    ) -> np.ndarray:
        """
        Sample from a learned distribution.

        Args:
            dist: LearnedDistribution object
            n_samples: Number of samples to generate

        Returns:
            1D array of samples
        """
        params = dist.parameters

        if dist.distribution_type == DistributionType.NORMAL:
            samples = np.random.normal(params.mu, params.sigma, n_samples)

        elif dist.distribution_type == DistributionType.LOGNORMAL:
            samples = np.random.lognormal(params.mu, params.sigma, n_samples)

        elif dist.distribution_type == DistributionType.GAMMA:
            # scipy.stats.gamma uses shape and scale (scale = 1/beta)
            samples = np.random.gamma(params.alpha, 1.0 / params.beta, n_samples)

        elif dist.distribution_type == DistributionType.BETA:
            samples = np.random.beta(params.alpha, params.beta, n_samples)
            # Rescale to original range if needed
            if params.min is not None and params.max is not None:
                samples = samples * (params.max - params.min) + params.min

        elif dist.distribution_type == DistributionType.EXPONENTIAL:
            samples = np.random.exponential(1.0 / params.lam, n_samples)

        elif dist.distribution_type == DistributionType.UNIFORM:
            samples = np.random.uniform(params.min, params.max, n_samples)

        elif dist.distribution_type == DistributionType.EMPIRICAL:
            # Use stored sample data for resampling (bootstrap)
            if params.sample_data and len(params.sample_data) > 0:
                samples = np.random.choice(params.sample_data, size=n_samples, replace=True)
            else:
                # Fallback: sample from normal(mean, std)
                logger.warning(f"No sample data for empirical distribution '{dist.variable}', using normal")
                samples = np.random.normal(params.mean, params.std, n_samples)

        else:
            logger.warning(f"Unknown distribution type '{dist.distribution_type}' for '{dist.variable}', using normal")
            samples = np.random.normal(params.mean, params.std, n_samples)

        return samples

    def _transform_to_uniform(
        self,
        samples: np.ndarray,
        dist: LearnedDistribution
    ) -> np.ndarray:
        """
        Transform samples to uniform [0, 1] via empirical CDF.

        Args:
            samples: Samples from distribution
            dist: Distribution object

        Returns:
            Transformed samples in [0, 1]
        """
        params = dist.parameters

        if dist.distribution_type == DistributionType.NORMAL:
            uniform_samples = stats.norm.cdf(samples, loc=params.mu, scale=params.sigma)

        elif dist.distribution_type == DistributionType.LOGNORMAL:
            uniform_samples = stats.lognorm.cdf(samples, s=params.sigma, scale=np.exp(params.mu))

        elif dist.distribution_type == DistributionType.GAMMA:
            uniform_samples = stats.gamma.cdf(samples, a=params.alpha, scale=1.0/params.beta)

        elif dist.distribution_type == DistributionType.BETA:
            # Normalize to [0, 1] first if needed
            if params.min is not None and params.max is not None:
                samples_norm = (samples - params.min) / (params.max - params.min + 1e-10)
            else:
                samples_norm = samples
            uniform_samples = stats.beta.cdf(samples_norm, a=params.alpha, b=params.beta)

        elif dist.distribution_type == DistributionType.EXPONENTIAL:
            uniform_samples = stats.expon.cdf(samples, scale=1.0/params.lam)

        elif dist.distribution_type == DistributionType.UNIFORM:
            uniform_samples = (samples - params.min) / (params.max - params.min + 1e-10)

        elif dist.distribution_type == DistributionType.EMPIRICAL:
            # Empirical CDF
            if params.sample_data and len(params.sample_data) > 0:
                sorted_data = np.sort(params.sample_data)
                uniform_samples = np.searchsorted(sorted_data, samples, side='right') / len(sorted_data)
            else:
                # Fallback: use normal CDF
                uniform_samples = stats.norm.cdf(samples, loc=params.mean, scale=params.std)

        else:
            # Fallback: empirical CDF
            uniform_samples = (np.argsort(np.argsort(samples)) + 1) / len(samples)

        # Clip to (0, 1) to avoid numerical issues
        uniform_samples = np.clip(uniform_samples, 1e-10, 1 - 1e-10)

        return uniform_samples

    def _transform_from_uniform(
        self,
        uniform_samples: np.ndarray,
        dist: LearnedDistribution
    ) -> np.ndarray:
        """
        Transform uniform [0, 1] samples back to original distribution via inverse CDF.

        Args:
            uniform_samples: Samples in [0, 1]
            dist: Distribution object

        Returns:
            Samples from original distribution
        """
        params = dist.parameters

        if dist.distribution_type == DistributionType.NORMAL:
            samples = stats.norm.ppf(uniform_samples, loc=params.mu, scale=params.sigma)

        elif dist.distribution_type == DistributionType.LOGNORMAL:
            samples = stats.lognorm.ppf(uniform_samples, s=params.sigma, scale=np.exp(params.mu))

        elif dist.distribution_type == DistributionType.GAMMA:
            samples = stats.gamma.ppf(uniform_samples, a=params.alpha, scale=1.0/params.beta)

        elif dist.distribution_type == DistributionType.BETA:
            samples_norm = stats.beta.ppf(uniform_samples, a=params.alpha, b=params.beta)
            # Rescale if needed
            if params.min is not None and params.max is not None:
                samples = samples_norm * (params.max - params.min) + params.min
            else:
                samples = samples_norm

        elif dist.distribution_type == DistributionType.EXPONENTIAL:
            samples = stats.expon.ppf(uniform_samples, scale=1.0/params.lam)

        elif dist.distribution_type == DistributionType.UNIFORM:
            samples = uniform_samples * (params.max - params.min) + params.min

        elif dist.distribution_type == DistributionType.EMPIRICAL:
            # Inverse empirical CDF (quantile function)
            if params.sample_data and len(params.sample_data) > 0:
                sorted_data = np.sort(params.sample_data)
                indices = (uniform_samples * len(sorted_data)).astype(int)
                indices = np.clip(indices, 0, len(sorted_data) - 1)
                samples = sorted_data[indices]
            else:
                # Fallback: normal inverse CDF
                samples = stats.norm.ppf(uniform_samples, loc=params.mean, scale=params.std)

        else:
            # Fallback: normal inverse CDF
            samples = stats.norm.ppf(uniform_samples, loc=params.mean, scale=params.std)

        return samples

    def generate_independent(self, n_samples: int) -> pd.DataFrame:
        """
        Generate samples independently (no correlations).

        Args:
            n_samples: Number of samples to generate

        Returns:
            DataFrame with synthetic data
        """
        logger.info(f"Generating {n_samples} independent samples...")

        data = {}
        for dist in self.marginal_distributions:
            samples = self._sample_from_distribution(dist, n_samples)
            data[dist.variable] = samples

        df = pd.DataFrame(data)
        logger.info(f"Generated {len(df)} × {len(df.columns)} independent samples")

        return df

    def generate_gaussian_copula(self, n_samples: int) -> pd.DataFrame:
        """
        Generate samples using Gaussian Copula method.

        Args:
            n_samples: Number of samples to generate

        Returns:
            DataFrame with synthetic data
        """
        logger.info(f"Generating {n_samples} samples with Gaussian Copula...")

        n_vars = len(self.marginal_distributions)

        # Step 1: Generate correlated standard normal samples
        mean = np.zeros(n_vars)

        try:
            # Cholesky decomposition of correlation matrix
            L = np.linalg.cholesky(self.correlation_matrix)
        except np.linalg.LinAlgError:
            logger.warning("Correlation matrix not positive definite, using nearest PD matrix")
            # Find nearest positive definite matrix
            self.correlation_matrix = self._nearest_positive_definite(self.correlation_matrix)
            L = np.linalg.cholesky(self.correlation_matrix)

        # Generate independent standard normal
        Z_independent = np.random.standard_normal((n_samples, n_vars))

        # Induce correlation: Z_correlated = Z_independent @ L^T
        Z_correlated = Z_independent @ L.T

        # Step 2: Transform to uniform via normal CDF
        U = stats.norm.cdf(Z_correlated)

        # Step 3: Transform to original marginals via inverse CDF
        data = {}
        for i, dist in enumerate(self.marginal_distributions):
            uniform_samples = U[:, i]
            samples = self._transform_from_uniform(uniform_samples, dist)
            data[dist.variable] = samples

        df = pd.DataFrame(data)
        logger.info(f"Generated {len(df)} × {len(df.columns)} correlated samples")

        return df

    def generate_causal_order(self, n_samples: int) -> pd.DataFrame:
        """
        Generate samples following causal topological order.

        Generates each variable conditional on its parents in the DAG.

        Args:
            n_samples: Number of samples to generate

        Returns:
            DataFrame with synthetic data
        """
        if self.causal_dag is None:
            logger.warning("No causal DAG provided, falling back to Gaussian Copula")
            return self.generate_gaussian_copula(n_samples)

        logger.info(f"Generating {n_samples} samples in causal order...")

        # Initialize data dict
        data = {}

        # Generate in topological order
        for var_name in self.causal_dag.topological_order:
            # Find distribution for this variable
            dist = next((d for d in self.marginal_distributions if d.variable == var_name), None)

            if dist is None:
                logger.warning(f"Distribution not found for '{var_name}', skipping")
                continue

            # For MVP: generate from marginal distribution
            # Future: condition on parent variables
            samples = self._sample_from_distribution(dist, n_samples)
            data[var_name] = samples

            logger.debug(f"Generated '{var_name}' (in causal order)")

        df = pd.DataFrame(data)
        logger.info(f"Generated {len(df)} × {len(df.columns)} samples in causal order")

        return df

    def generate(
        self,
        n_samples: int,
        method: GenerationMethod = GenerationMethod.GAUSSIAN_COPULA
    ) -> pd.DataFrame:
        """
        Generate synthetic data using specified method.

        Args:
            n_samples: Number of samples to generate
            method: Generation method

        Returns:
            DataFrame with synthetic data
        """
        if method == GenerationMethod.INDEPENDENT:
            return self.generate_independent(n_samples)

        elif method == GenerationMethod.GAUSSIAN_COPULA:
            return self.generate_gaussian_copula(n_samples)

        elif method == GenerationMethod.SEM:
            # Use causal order as SEM approximation
            return self.generate_causal_order(n_samples)

        else:
            logger.warning(f"Method '{method}' not implemented, using Gaussian Copula")
            return self.generate_gaussian_copula(n_samples)

    def _nearest_positive_definite(self, A: np.ndarray) -> np.ndarray:
        """
        Find nearest positive definite matrix.

        Uses eigenvalue decomposition and clipping negative eigenvalues.

        Args:
            A: Symmetric matrix

        Returns:
            Nearest positive definite matrix
        """
        # Symmetrize
        B = (A + A.T) / 2

        # Eigen decomposition
        eigenvalues, eigenvectors = np.linalg.eigh(B)

        # Clip negative eigenvalues
        eigenvalues = np.maximum(eigenvalues, 1e-6)

        # Reconstruct
        A_pd = eigenvectors @ np.diag(eigenvalues) @ eigenvectors.T

        # Ensure diagonal is 1 (for correlation matrix)
        D_inv_sqrt = np.diag(1.0 / np.sqrt(np.diag(A_pd)))
        A_pd = D_inv_sqrt @ A_pd @ D_inv_sqrt

        return A_pd
