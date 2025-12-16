"""
Variable Mapper - Maps literature variable names to NHANES variable codes.

Uses BioBERT embeddings for semantic similarity matching and LLM validation.
"""

import logging
import asyncio
from typing import List, Dict, Optional, Tuple
import numpy as np
import pandas as pd
from anthropic import AsyncAnthropic
import torch
from transformers import AutoTokenizer, AutoModel
from sklearn.metrics.pairwise import cosine_similarity

from ..models.synthesis_models import (
    NHANESVariableMapping,
    VariableMappingResult,
)

logger = logging.getLogger(__name__)


class VariableMapper:
    """
    Maps literature variable names to NHANES variable codes using semantic similarity.

    Process:
    1. Load NHANES variable metadata (descriptions)
    2. Encode variable descriptions with BioBERT
    3. For each literature variable, find top-k NHANES matches by cosine similarity
    4. Use LLM to validate and select best match
    """

    def __init__(
        self,
        anthropic_client: AsyncAnthropic,
        biobert_model_name: str = "dmis-lab/biobert-v1.1",
        device: Optional[str] = None,
    ):
        """
        Args:
            anthropic_client: Claude API client for LLM validation
            biobert_model_name: BioBERT model identifier
            device: torch device ('cuda', 'cpu', or None for auto)
        """
        self.anthropic = anthropic_client
        self.claude_model = "claude-3-5-sonnet-20250219"  # For reasoning

        # BioBERT setup
        logger.info(f"Loading BioBERT model: {biobert_model_name}")
        self.tokenizer = AutoTokenizer.from_pretrained(biobert_model_name)
        self.model = AutoModel.from_pretrained(biobert_model_name)

        # Device setup
        if device is None:
            self.device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        else:
            self.device = torch.device(device)

        self.model = self.model.to(self.device)
        self.model.eval()

        logger.info(f"BioBERT loaded on device: {self.device}")

        # NHANES metadata cache
        self.nhanes_variables: Optional[pd.DataFrame] = None
        self.nhanes_embeddings: Optional[np.ndarray] = None

    def encode_text(
        self,
        texts: List[str],
        batch_size: int = 32,
        show_progress: bool = False
    ) -> np.ndarray:
        """
        Encode texts using BioBERT.

        Args:
            texts: List of text strings
            batch_size: Batch size for encoding
            show_progress: Whether to show progress

        Returns:
            numpy array of embeddings (n_texts, embedding_dim)
        """
        embeddings = []

        for i in range(0, len(texts), batch_size):
            batch_texts = texts[i:i+batch_size]

            # Tokenize
            encoded = self.tokenizer(
                batch_texts,
                padding=True,
                truncation=True,
                max_length=512,
                return_tensors='pt'
            )

            # Move to device
            encoded = {k: v.to(self.device) for k, v in encoded.items()}

            # Get embeddings
            with torch.no_grad():
                outputs = self.model(**encoded)
                # Use [CLS] token embedding (first token)
                batch_embeddings = outputs.last_hidden_state[:, 0, :].cpu().numpy()

            embeddings.append(batch_embeddings)

            if show_progress and (i // batch_size + 1) % 10 == 0:
                logger.info(f"Encoded {i + len(batch_texts)}/{len(texts)} texts")

        return np.vstack(embeddings)

    def load_nhanes_metadata(
        self,
        metadata_path: Optional[str] = None,
        cycle: str = "2017-2018"
    ) -> pd.DataFrame:
        """
        Load NHANES variable metadata.

        Args:
            metadata_path: Path to CSV with NHANES metadata (optional)
            cycle: NHANES cycle (if fetching from CDC)

        Returns:
            DataFrame with columns: variable_name, variable_description, component
        """
        if metadata_path:
            # Load from provided CSV
            logger.info(f"Loading NHANES metadata from {metadata_path}")
            df = pd.read_csv(metadata_path)
        else:
            # Fetch from CDC (using simple fetcher similar to notebook)
            logger.info(f"Fetching NHANES metadata for cycle {cycle}")
            # TODO: Integrate with existing NHANES data loader
            # For now, assume metadata is pre-fetched
            raise NotImplementedError(
                "Automatic metadata fetching not yet implemented. "
                "Please provide metadata_path to CSV file."
            )

        # Validate required columns
        required_cols = ['variable_name', 'variable_description']
        missing_cols = [col for col in required_cols if col not in df.columns]
        if missing_cols:
            raise ValueError(f"NHANES metadata missing required columns: {missing_cols}")

        self.nhanes_variables = df
        logger.info(f"Loaded {len(df)} NHANES variables")

        return df

    def encode_nhanes_metadata(self, force_recompute: bool = False):
        """
        Encode NHANES variable descriptions with BioBERT.

        Args:
            force_recompute: Force re-encoding even if embeddings exist
        """
        if self.nhanes_variables is None:
            raise ValueError("Must call load_nhanes_metadata() first")

        if self.nhanes_embeddings is not None and not force_recompute:
            logger.info("Using cached NHANES embeddings")
            return

        logger.info(f"Encoding {len(self.nhanes_variables)} NHANES variable descriptions...")

        # Combine variable name and description for richer context
        texts = [
            f"{row['variable_name']}: {row['variable_description']}"
            for _, row in self.nhanes_variables.iterrows()
        ]

        self.nhanes_embeddings = self.encode_text(texts, batch_size=32, show_progress=True)
        logger.info(f"NHANES embeddings shape: {self.nhanes_embeddings.shape}")

    def find_candidate_mappings(
        self,
        literature_variable: str,
        top_k: int = 5,
        min_similarity: float = 0.5
    ) -> List[Tuple[int, float]]:
        """
        Find top-k NHANES variables most similar to literature variable.

        Args:
            literature_variable: Variable name from literature
            top_k: Number of candidates to return
            min_similarity: Minimum cosine similarity threshold

        Returns:
            List of (nhanes_index, similarity_score) tuples
        """
        if self.nhanes_embeddings is None:
            raise ValueError("Must call encode_nhanes_metadata() first")

        # Encode literature variable
        lit_embedding = self.encode_text([literature_variable], batch_size=1)

        # Compute cosine similarities
        similarities = cosine_similarity(lit_embedding, self.nhanes_embeddings)[0]

        # Get top-k indices
        top_indices = np.argsort(similarities)[::-1][:top_k]

        # Filter by minimum similarity
        candidates = [
            (idx, similarities[idx])
            for idx in top_indices
            if similarities[idx] >= min_similarity
        ]

        return candidates

    async def validate_mapping_with_llm(
        self,
        literature_variable: str,
        nhanes_candidates: List[Dict[str, any]],
        context: str = ""
    ) -> Optional[Dict[str, any]]:
        """
        Use LLM to validate and select best NHANES mapping.

        Args:
            literature_variable: Variable name from literature
            nhanes_candidates: List of candidate NHANES variables
            context: Additional context (hypothesis, variable role, etc.)

        Returns:
            Best mapping with LLM reasoning, or None if no valid mapping
        """
        if not nhanes_candidates:
            return None

        # Construct prompt
        candidates_text = "\n".join([
            f"{i+1}. {c['variable_name']} ({c['variable_code']}): {c['description']} "
            f"[Similarity: {c['similarity']:.3f}]"
            for i, c in enumerate(nhanes_candidates)
        ])

        prompt = f"""You are a medical data expert helping map variable names from research literature to NHANES (National Health and Nutrition Examination Survey) variable codes.

**Task**: Determine if the literature variable "{literature_variable}" matches any of the NHANES variables below.

**Context**: {context if context else "No additional context provided"}

**NHANES Candidate Variables**:
{candidates_text}

**Instructions**:
1. Analyze each candidate variable
2. Determine if any candidate is a valid match for "{literature_variable}"
3. Consider: semantic meaning, units, measurement type, population
4. If multiple candidates match, choose the most specific/relevant one

**Output Format** (JSON):
{{
    "is_valid_match": true/false,
    "best_match_index": 1-{len(nhanes_candidates)} or null,
    "reasoning": "Detailed explanation of your decision",
    "confidence": "high"/"medium"/"low"
}}

Respond with ONLY the JSON object, no additional text."""

        try:
            # Call Claude
            response = await self.anthropic.messages.create(
                model=self.claude_model,
                max_tokens=1024,
                temperature=0.0,
                messages=[{
                    "role": "user",
                    "content": prompt
                }]
            )

            # Parse response
            response_text = response.content[0].text.strip()

            # Extract JSON (handle potential markdown code blocks)
            if response_text.startswith("```"):
                lines = response_text.split("\n")
                response_text = "\n".join(lines[1:-1])

            import json
            result = json.loads(response_text)

            # Validate and construct mapping
            if result.get("is_valid_match") and result.get("best_match_index"):
                idx = result["best_match_index"] - 1  # Convert 1-indexed to 0-indexed
                if 0 <= idx < len(nhanes_candidates):
                    best_candidate = nhanes_candidates[idx]
                    return {
                        "nhanes_code": best_candidate["variable_code"],
                        "nhanes_description": best_candidate["description"],
                        "nhanes_component": best_candidate.get("component"),
                        "similarity_score": best_candidate["similarity"],
                        "llm_validated": True,
                        "llm_reasoning": result["reasoning"],
                        "llm_confidence": result.get("confidence", "medium")
                    }

            # No valid match
            logger.info(f"LLM found no valid match for '{literature_variable}': {result['reasoning']}")
            return None

        except Exception as e:
            logger.error(f"LLM validation failed for '{literature_variable}': {e}")
            # Fallback: return top candidate without LLM validation
            if nhanes_candidates:
                best = nhanes_candidates[0]
                return {
                    "nhanes_code": best["variable_code"],
                    "nhanes_description": best["description"],
                    "nhanes_component": best.get("component"),
                    "similarity_score": best["similarity"],
                    "llm_validated": False,
                    "llm_reasoning": f"LLM validation failed: {e}",
                    "llm_confidence": "low"
                }
            return None

    async def map_variables(
        self,
        literature_variables: List[str],
        context: str = "",
        top_k: int = 5,
        min_similarity: float = 0.5,
        use_llm_validation: bool = True
    ) -> VariableMappingResult:
        """
        Map literature variable names to NHANES variable codes.

        Args:
            literature_variables: List of variable names from literature
            context: Additional context for LLM (hypothesis, etc.)
            top_k: Number of candidates to consider per variable
            min_similarity: Minimum similarity threshold
            use_llm_validation: Whether to use LLM for validation

        Returns:
            VariableMappingResult with mappings, unmapped variables, warnings
        """
        if self.nhanes_embeddings is None:
            raise ValueError("Must call encode_nhanes_metadata() first")

        mappings = []
        unmapped = []
        warnings = []

        logger.info(f"Mapping {len(literature_variables)} literature variables to NHANES...")

        for lit_var in literature_variables:
            logger.info(f"Processing '{lit_var}'...")

            # Find candidate mappings
            candidates = self.find_candidate_mappings(
                lit_var,
                top_k=top_k,
                min_similarity=min_similarity
            )

            if not candidates:
                logger.warning(f"No NHANES candidates found for '{lit_var}' (similarity < {min_similarity})")
                unmapped.append(lit_var)
                warnings.append(f"No similar NHANES variables found for '{lit_var}'")
                continue

            # Format candidates for LLM
            candidate_dicts = []
            for idx, sim_score in candidates:
                nhanes_row = self.nhanes_variables.iloc[idx]
                candidate_dicts.append({
                    "variable_code": nhanes_row["variable_name"],
                    "variable_name": nhanes_row["variable_name"],
                    "description": nhanes_row["variable_description"],
                    "component": nhanes_row.get("component", "Unknown"),
                    "similarity": float(sim_score)
                })

            # Validate with LLM
            if use_llm_validation:
                mapping_result = await self.validate_mapping_with_llm(
                    lit_var,
                    candidate_dicts,
                    context=context
                )
            else:
                # Use top candidate without LLM validation
                best = candidate_dicts[0]
                mapping_result = {
                    "nhanes_code": best["variable_code"],
                    "nhanes_description": best["description"],
                    "nhanes_component": best.get("component"),
                    "similarity_score": best["similarity"],
                    "llm_validated": False,
                    "llm_reasoning": "LLM validation disabled",
                    "llm_confidence": "medium"
                }

            if mapping_result:
                # Create NHANESVariableMapping
                mapping = NHANESVariableMapping(
                    literature_name=lit_var,
                    nhanes_code=mapping_result["nhanes_code"],
                    nhanes_description=mapping_result["nhanes_description"],
                    nhanes_component=mapping_result.get("nhanes_component"),
                    similarity_score=mapping_result["similarity_score"],
                    llm_validated=mapping_result["llm_validated"],
                    llm_reasoning=mapping_result.get("llm_reasoning")
                )
                mappings.append(mapping)

                logger.info(
                    f"Mapped '{lit_var}' → {mapping.nhanes_code} "
                    f"(similarity={mapping.similarity_score:.3f}, "
                    f"llm_validated={mapping.llm_validated})"
                )
            else:
                unmapped.append(lit_var)
                warnings.append(f"LLM rejected all candidates for '{lit_var}'")

        # Construct result
        result = VariableMappingResult(
            success=len(mappings) > 0,
            mappings=mappings,
            unmapped_variables=unmapped,
            warnings=warnings
        )

        logger.info(
            f"Variable mapping complete: {len(mappings)} mapped, "
            f"{len(unmapped)} unmapped"
        )

        return result
