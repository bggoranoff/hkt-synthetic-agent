import argparse
import os

from src.tracing import bundle_zip


def main():
    parser = argparse.ArgumentParser(description="Bundle traces and evals into a zip for trace-analysis")
    parser.add_argument("--traces", default="traces", help="Directory containing trace JSON files")
    parser.add_argument("--evals", default="evals", help="Directory containing eval JSON files")
    parser.add_argument("--output", default="bundle.zip", help="Output zip file path")
    args = parser.parse_args()

    if not os.path.isdir(args.traces):
        print(f"Traces directory not found: {args.traces}")
        return

    bundle_zip(args.traces, args.evals if os.path.isdir(args.evals) else None, args.output)

    trace_count = len([f for f in os.listdir(args.traces) if f.endswith(".json")])
    eval_count = len([f for f in os.listdir(args.evals) if f.endswith(".json")]) if os.path.isdir(args.evals) else 0
    print(f"Bundled {trace_count} traces + {eval_count} eval suites -> {args.output}")


if __name__ == "__main__":
    main()
