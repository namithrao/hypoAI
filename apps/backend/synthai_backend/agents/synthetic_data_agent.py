"""
Synthetic Data Agent - Orchestrates synthetic data generation pipeline.

This agent coordinates all synthesis modules to generate realistic synthetic health data
by combining literature-derived constraints with real NHANES data distributions.
"""

import logging
import time
from typing import List, Dict, Optional, Any
from pathlib import Path
import pandas as pd
from anthropic import AsyncAnthropic

from ..models.synthesis_models import (
    SyntheticDataRequest,
    SyntheticDataAgentResult,
    SyntheticDataResult,
    SyntheticDataMetadata,
    GenerationConfig,
    GenerationMethod,
)
from ..models.literature_models import (
    SynthesisInput,
    Variable,
    Relationship,
    TypicalRange,
)

from ..synthesis.variable_mapper import VariableMapper
from ..synthesis.distribution_learner import DistributionLearner
from ..synthesis.causal_model import CausalStructureBuilder
from ..synthesis.data_generator import SyntheticDataGenerator
from ..synthesis.plausibility_validator import PlausibilityValidator
from ..synthesis.power_analysis import PowerAnalyzer

logger = logging.getLogger(__name__)


class SyntheticDataAgent:
    """
    Main orchestrator for synthetic data generation.

    Pipeline:
    1. Variable Mapping: Map literature variables → NHANES codes (BioBERT + LLM)
    2. Distribution Learning: Learn distributions from NHANES data + literature priors
    3. Causal Structure: Build DAG from literature relationships
    4. Data Generation: Generate synthetic samples (Gaussian Copula)
    5. Validation: Check medical plausibility
    6. Power Analysis: Compute statistical power (optional)
    """

    def __init__(
        self,
        anthropic_client: AsyncAnthropic,
        nhanes_data_dir: str = "./nhanes_output",
        nhanes_metadata_path: Optional[str] = None
    ):
        """
        Args:
            anthropic_client: Claude API client
            nhanes_data_dir: Directory with NHANES CSV files
            nhanes_metadata_path: Path to NHANES variable metadata CSV
        """
        self.anthropic = anthropic_client
        self.nhanes_data_dir = Path(nhanes_data_dir)
        self.nhanes_metadata_path = nhanes_metadata_path

        # Initialize modules
        self.variable_mapper = VariableMapper(anthropic_client)
        self.distribution_learner = DistributionLearner()
        self.causal_builder = CausalStructureBuilder()
        self.data_generator = SyntheticDataGenerator()
        self.plausibility_validator = PlausibilityValidator(anthropic_client, enable_llm_validation=True)
        self.power_analyzer = PowerAnalyzer()

        logger.info("Synthetic Data Agent initialized")

    async def generate_synthetic_data(
        self,
        request: SyntheticDataRequest
    ) -> SyntheticDataAgentResult:
        """
        Generate synthetic data from literature synthesis input.

        Args:
            request: SyntheticDataRequest with hypothesis, synthesis_input, config

        Returns:
            SyntheticDataAgentResult with synthetic data, power analysis, metadata
        """
        start_time = time.time()

        try:
            logger.info(f"Starting synthetic data generation for hypothesis: {request.hypothesis[:100]}...")

            # Parse synthesis input
            synthesis_input = SynthesisInput(**request.synthesis_input)
            logger.info(f"Synthesis input: {len(synthesis_input.variables)} variables, {len(synthesis_input.correlations)} correlations")

            # Get generation config
            config = request.generation_config or GenerationConfig(sample_size=request.sample_size)

            # Step 1: Variable Mapping
            logger.info("Step 1/6: Mapping variables to NHANES codes...")
            mapping_result = await self._map_variables(synthesis_input, request.hypothesis)

            if not mapping_result.success:
                return SyntheticDataAgentResult(
                    success=False,
                    synthetic_data_result=None,
                    power_analysis=None,
                    execution_time_seconds=time.time() - start_time,
                    error_message=f"Variable mapping failed: {mapping_result.warnings}"
                )

            # Step 2: Load NHANES Data
            logger.info("Step 2/6: Loading NHANES data...")
            nhanes_data = self._load_nhanes_data(request.nhanes_cycle, request.nhanes_data_path, mapping_result.mappings)

            # Step 3: Learn Distributions
            logger.info("Step 3/6: Learning distributions from NHANES data...")
            dist_learning_result = self._learn_distributions(
                nhanes_data,
                mapping_result.mappings,
                synthesis_input
            )

            if not dist_learning_result.success:
                return SyntheticDataAgentResult(
                    success=False,
                    synthetic_data_result=None,
                    power_analysis=None,
                    execution_time_seconds=time.time() - start_time,
                    error_message=f"Distribution learning failed: {dist_learning_result.warnings}"
                )

            # Step 4: Build Causal Structure
            logger.info("Step 4/6: Building causal DAG...")
            causal_dag = self._build_causal_structure(synthesis_input)

            # Step 5: Generate Synthetic Data
            logger.info("Step 5/6: Generating synthetic data...")
            synthetic_df, validation_result = self._generate_data(
                dist_learning_result,
                causal_dag,
                config
            )

            if synthetic_df is None or len(synthetic_df) == 0:
                return SyntheticDataAgentResult(
                    success=False,
                    synthetic_data_result=None,
                    power_analysis=None,
                    execution_time_seconds=time.time() - start_time,
                    error_message="Failed to generate synthetic data"
                )

            # Step 6: Power Analysis (optional)
            power_analysis_result = None
            if request.run_power_analysis:
                logger.info("Step 6/6: Running power analysis...")
                power_analysis_result = self._run_power_analysis(
                    synthesis_input,
                    request.power_analysis_sample_sizes
                )

            # Construct result
            metadata = SyntheticDataMetadata(
                hypothesis=request.hypothesis,
                sample_size=len(synthetic_df),
                generation_config=config,
                variable_mappings=mapping_result.mappings,
                distributions_used=dist_learning_result.marginal_distributions,
                causal_structure=causal_dag,
                validation_result=validation_result,
                warnings=mapping_result.warnings + dist_learning_result.warnings
            )

            synthetic_data_result = SyntheticDataResult(
                success=True,
                data=synthetic_df.to_dict(orient='list'),
                metadata=metadata,
                power_analysis=power_analysis_result.model_dump() if power_analysis_result else None,
                error_message=None
            )

            execution_time = time.time() - start_time

            logger.info(f"Synthetic data generation complete in {execution_time:.2f}s")

            return SyntheticDataAgentResult(
                success=True,
                synthetic_data_result=synthetic_data_result,
                power_analysis=power_analysis_result,
                execution_time_seconds=execution_time,
                error_message=None
            )

        except Exception as e:
            logger.error(f"Synthetic data generation failed: {e}", exc_info=True)
            return SyntheticDataAgentResult(
                success=False,
                synthetic_data_result=None,
                power_analysis=None,
                execution_time_seconds=time.time() - start_time,
                error_message=str(e)
            )

    async def _map_variables(
        self,
        synthesis_input: SynthesisInput,
        context: str
    ):
        """
        Map literature variable names to NHANES codes.

        Args:
            synthesis_input: Synthesis input with variables
            context: Hypothesis for context

        Returns:
            VariableMappingResult
        """
        # Load NHANES metadata if not already loaded
        if self.variable_mapper.nhanes_variables is None:
            if self.nhanes_metadata_path:
                self.variable_mapper.load_nhanes_metadata(self.nhanes_metadata_path)
            else:
                # Try to find metadata file
                metadata_file = self.nhanes_data_dir / "nhanes_variable_metadata.csv"
                if metadata_file.exists():
                    self.variable_mapper.load_nhanes_metadata(str(metadata_file))
                else:
                    raise FileNotFoundError(
                        f"NHANES metadata not found. Please provide nhanes_metadata_path or place "
                        f"metadata at {metadata_file}"
                    )

            # Encode NHANES metadata
            self.variable_mapper.encode_nhanes_metadata()

        # Extract variable names
        variable_names = [var.name for var in synthesis_input.variables]

        # Map variables
        mapping_result = await self.variable_mapper.map_variables(
            variable_names,
            context=context,
            use_llm_validation=True
        )

        return mapping_result

    def _load_nhanes_data(
        self,
        cycle: str,
        custom_data_path: Optional[str],
        mappings
    ) -> pd.DataFrame:
        """
        Load NHANES data for mapped variables.

        Args:
            cycle: NHANES cycle (e.g., "2017-2018")
            custom_data_path: Custom data path (optional)
            mappings: Variable mappings

        Returns:
            DataFrame with NHANES data
        """
        if custom_data_path:
            data_path = Path(custom_data_path)
        else:
            # Look for merged NHANES file
            cycle_name = cycle.replace('-', '_')
            data_path = self.nhanes_data_dir / f"nhanes_{cycle_name}_merged.csv"

            if not data_path.exists():
                raise FileNotFoundError(
                    f"NHANES data file not found: {data_path}. "
                    f"Please run nhanes_data_loader_all_years.py first or provide custom_data_path"
                )

        # Load data
        nhanes_codes = [m.nhanes_code for m in mappings]
        nhanes_data = self.distribution_learner.load_nhanes_data(
            str(data_path),
            nhanes_codes
        )

        return nhanes_data

    def _learn_distributions(
        self,
        nhanes_data: pd.DataFrame,
        mappings,
        synthesis_input: SynthesisInput
    ):
        """
        Learn distributions from NHANES data with literature priors.

        Args:
            nhanes_data: NHANES data
            mappings: Variable mappings
            synthesis_input: Synthesis input with literature priors

        Returns:
            DistributionLearningResult
        """
        # Extract literature priors
        literature_priors = {}
        for var in synthesis_input.variables:
            if var.range:
                literature_priors[var.name] = TypicalRange(
                    min=var.range.get('min'),
                    max=var.range.get('max'),
                    mean=var.range.get('mean'),
                    sd=var.range.get('sd')
                )

        # Learn distributions
        dist_result = self.distribution_learner.learn_distributions(
            nhanes_data,
            mappings,
            literature_priors=literature_priors,
            prior_weight=0.3  # 30% weight to literature, 70% to NHANES
        )

        return dist_result

    def _build_causal_structure(self, synthesis_input: SynthesisInput):
        """
        Build causal DAG from synthesis input.

        Args:
            synthesis_input: Synthesis input

        Returns:
            CausalDAG or None
        """
        # Convert synthesis input to Variable/Relationship format
        # For MVP: use simple role-based DAG
        variable_names = [var.name for var in synthesis_input.variables]
        variable_roles = {var.name: self._infer_role(var) for var in synthesis_input.variables}

        # Build simple DAG
        causal_dag = self.causal_builder.build_simple_dag(
            variable_names,
            variable_roles
        )

        return causal_dag

    def _infer_role(self, var) -> Any:
        """
        Infer variable role from type/name.

        Args:
            var: SynthesisVariable

        Returns:
            VariableRole
        """
        from ..models.literature_models import VariableRole

        # Simple heuristic: assume continuous predictors, first is outcome
        # TODO: Improve role inference using LLM or explicit field in SynthesisVariable
        return VariableRole.PREDICTOR

    def _generate_data(
        self,
        dist_learning_result,
        causal_dag,
        config: GenerationConfig
    ):
        """
        Generate synthetic data with validation.

        Args:
            dist_learning_result: Distribution learning result
            causal_dag: Causal DAG
            config: Generation config

        Returns:
            (DataFrame, ValidationResult) tuple
        """
        # Fit generator
        self.data_generator.fit(
            dist_learning_result.marginal_distributions,
            dist_learning_result.correlation_matrix,
            causal_dag
        )

        # Generate with rejection sampling if validation enabled
        if config.validate_plausibility:
            logger.info("Generating with plausibility validation (rejection sampling)...")

            generator_func = lambda n: self.data_generator.generate(n, config.method)

            synthetic_df, validation_result = self.plausibility_validator.rejection_sampling(
                generator_func,
                target_n_samples=config.sample_size,
                max_iterations=10,
                min_acceptance_rate=config.max_rejection_rate
            )
        else:
            logger.info("Generating without validation...")
            synthetic_df = self.data_generator.generate(config.sample_size, config.method)

            # Validate for reporting (but don't reject)
            validation_result = self.plausibility_validator.validate_batch(synthetic_df, use_llm=False)

        return synthetic_df, validation_result

    def _run_power_analysis(
        self,
        synthesis_input: SynthesisInput,
        sample_sizes: List[int]
    ):
        """
        Run power analysis.

        Args:
            synthesis_input: Synthesis input with correlations
            sample_sizes: Sample sizes to evaluate

        Returns:
            PowerAnalysisResult
        """
        # Convert correlations to Relationship format
        relationships = []
        from ..models.literature_models import (
            Relationship,
            RelationshipType,
            RelationshipDirection,
            EffectSize
        )

        for corr in synthesis_input.correlations:
            direction = RelationshipDirection.POSITIVE if corr.correlation > 0 else RelationshipDirection.NEGATIVE

            relationships.append(Relationship(
                var1=corr.var1,
                var2=corr.var2,
                type=RelationshipType.CORRELATION,
                direction=direction,
                effect_size=EffectSize(metric="correlation", value=abs(corr.correlation))
            ))

        # Run power analysis
        power_result = self.power_analyzer.run_power_analysis(
            relationships,
            outcome_variable=None,  # TODO: Infer outcome variable
            sample_sizes=sample_sizes
        )

        return power_result
