"""
Mock Literature Output Validator

Validates mock Literature Agent output JSON files against the SynthesisInput schema.
"""

import json
import sys
from pathlib import Path
from typing import Dict, Any

# Add backend to path
backend_path = Path(__file__).parent.parent / "apps" / "backend"
sys.path.insert(0, str(backend_path))

try:
    from synthai_backend.models.literature_models import SynthesisInput
    from pydantic import ValidationError
except ImportError as e:
    print(f"❌ Import error: {e}")
    print("   Make sure you've installed backend dependencies:")
    print("   cd apps/backend && pip install -r requirements.txt")
    sys.exit(1)


def validate_mock_output(json_path: str) -> bool:
    """
    Validate mock Literature Agent output.

    Args:
        json_path: Path to JSON file

    Returns:
        True if valid, False otherwise
    """
    print(f"📄 Loading mock output from: {json_path}")
    print()

    # Load JSON
    try:
        with open(json_path, 'r') as f:
            data = json.load(f)
    except FileNotFoundError:
        print(f"❌ File not found: {json_path}")
        return False
    except json.JSONDecodeError as e:
        print(f"❌ Invalid JSON: {e}")
        return False

    # Validate schema
    try:
        synthesis_input = SynthesisInput(**data)
        print("✅ Schema validation passed!")
        print()

        # Print summary
        print("📊 Mock Literature Output Summary")
        print("=" * 60)
        print(f"Hypothesis: {synthesis_input.hypothesis}")
        print(f"Source: {synthesis_input.source}")
        print()

        print(f"Variables: {len(synthesis_input.variables)}")
        for i, var in enumerate(synthesis_input.variables, 1):
            range_str = ""
            if var.range:
                if var.range.get('mean') is not None:
                    range_str = f"mean={var.range['mean']}"
                if var.range.get('sd') is not None:
                    range_str += f", sd={var.range['sd']}"

            units_str = f" ({var.units})" if var.units else ""
            print(f"  {i}. {var.name} [{var.type}] - {var.distribution}{units_str}")
            if range_str:
                print(f"     {range_str}")

        print()
        print(f"Correlations: {len(synthesis_input.correlations)}")
        for i, corr in enumerate(synthesis_input.correlations, 1):
            sign = "↑" if corr.correlation > 0 else "↓"
            strength = abs(corr.correlation)
            strength_label = "strong" if strength > 0.3 else "moderate" if strength > 0.2 else "weak"
            print(f"  {i}. {corr.var1} ~ {corr.var2}: r={corr.correlation:.2f} {sign} ({strength_label})")

        print()
        print("=" * 60)
        print("✅ Validation complete!")
        print()

        # Save validated output
        validated_path = Path(json_path).with_suffix('.validated.json')
        with open(validated_path, 'w') as f:
            json.dump(synthesis_input.model_dump(), f, indent=2)

        print(f"💾 Validated output saved to: {validated_path}")

        return True

    except ValidationError as e:
        print("❌ Schema validation failed!")
        print()
        print("Validation errors:")
        for error in e.errors():
            loc = " -> ".join(str(x) for x in error['loc'])
            print(f"  • {loc}: {error['msg']}")
        print()
        return False


def main():
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Validate mock Literature Agent output JSON"
    )
    parser.add_argument(
        "json_file",
        nargs='?',
        default="../data/mock_literature_outputs/bone_health_hypothesis.json",
        help="Path to JSON file to validate"
    )

    args = parser.parse_args()

    # Resolve path
    json_path = Path(args.json_file)
    if not json_path.is_absolute():
        json_path = Path(__file__).parent / json_path

    # Validate
    success = validate_mock_output(str(json_path))

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
