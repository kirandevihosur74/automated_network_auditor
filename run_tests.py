#!/usr/bin/env python3
"""
Test Runner Script for Automated Network Auditor

This script provides a convenient way to run all tests and generate coverage reports.

Usage:
    python run_tests.py [--verbose] [--coverage] [--html]
"""

import argparse
import subprocess
import sys
from pathlib import Path


def run_tests(verbose: bool = False, coverage: bool = False, html: bool = False):
    """
    Run pytest with optional coverage reporting.
    
    Args:
        verbose: Enable verbose output
        coverage: Generate coverage report
        html: Generate HTML coverage report
    """
    # Build pytest command
    cmd = ["python", "-m", "pytest", "tests/"]
    
    if verbose:
        cmd.append("-v")
    
    if coverage:
        cmd.extend(["--cov=.", "--cov-report=term-missing"])
        
        if html:
            cmd.append("--cov-report=html:output/coverage")
    
    # Add color output
    cmd.append("--color=yes")
    
    print(f"Running: {' '.join(cmd)}")
    print("-" * 60)
    
    result = subprocess.run(cmd, cwd=Path(__file__).parent)
    
    if result.returncode == 0:
        print("\n" + "=" * 60)
        print("✅ All tests passed!")
        if html:
            print(f"📊 Coverage report: output/coverage/index.html")
    else:
        print("\n" + "=" * 60)
        print("❌ Some tests failed!")
    
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description="Run tests for Network Auditor")
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose output")
    parser.add_argument("-c", "--coverage", action="store_true", help="Generate coverage report")
    parser.add_argument("--html", action="store_true", help="Generate HTML coverage report")
    
    args = parser.parse_args()
    
    # If HTML requested, coverage is required
    if args.html:
        args.coverage = True
    
    sys.exit(run_tests(args.verbose, args.coverage, args.html))


if __name__ == "__main__":
    main()
