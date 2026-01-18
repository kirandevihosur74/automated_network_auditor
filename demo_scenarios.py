#!/usr/bin/env python3
"""
Demo Scenarios Script for Automated Network Auditor

This script runs multiple audit scenarios to demonstrate the tool's capabilities.
It generates output for screenshots and documentation.

Usage:
    python demo_scenarios.py [--all] [--pass] [--fail] [--unreachable]

Output is saved to the output/ directory.
"""

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

from rich.console import Console
from rich.panel import Panel

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

from auditor import NetworkAuditor


# Create console with record mode for capturing output
console = Console(record=True)


def ensure_output_dirs():
    """Create output directories if they don't exist."""
    dirs = [
        "output/reports",
        "output/screenshots",
        "output/logs",
    ]
    for d in dirs:
        Path(d).mkdir(parents=True, exist_ok=True)


def save_output(filename: str, content: str):
    """Save captured output to file."""
    output_path = Path("output/screenshots") / filename
    with open(output_path, "w") as f:
        f.write(content)
    print(f"Saved: {output_path}")


def run_pass_scenario():
    """
    Run scenario where all switches pass audit.
    
    This demonstrates the happy path where network matches intent.
    """
    console.print()
    console.print(Panel.fit(
        "[bold green]SCENARIO: All Switches Pass[/bold green]\n"
        "[dim]Network matches intent perfectly[/dim]",
        border_style="green"
    ))
    console.print()

    # Create a custom auditor that returns passing data
    auditor = NetworkAuditor("intent.yml", verbose=True, mock_mode=True)
    report = auditor.run_audit()
    
    return report


def run_fail_bgp_scenario():
    """
    Run scenario where BGP audit fails.
    
    This demonstrates detection of missing BGP neighbors.
    """
    console.print()
    console.print(Panel.fit(
        "[bold yellow]SCENARIO: BGP Neighbor Missing[/bold yellow]\n"
        "[dim]Simulating configuration drift[/dim]",
        border_style="yellow"
    ))
    console.print()

    # We'll modify the mock to return missing neighbor
    auditor = NetworkAuditor("intent.yml", verbose=True, mock_mode=True)
    
    # Override mock for spine1 to simulate BGP failure
    original_method = auditor._get_mock_live_state
    def mock_with_bgp_fail(hostname, scenario="pass"):
        if hostname == "spine1":
            return original_method(hostname, scenario="fail_bgp")
        return original_method(hostname, scenario)
    
    auditor._get_mock_live_state = mock_with_bgp_fail
    report = auditor.run_audit()
    
    return report


def run_fail_vlan_scenario():
    """
    Run scenario where VLAN audit fails.
    
    This demonstrates detection of missing VLANs.
    """
    console.print()
    console.print(Panel.fit(
        "[bold yellow]SCENARIO: VLAN Missing[/bold yellow]\n"
        "[dim]Simulating missing VLAN on leaf switch[/dim]",
        border_style="yellow"
    ))
    console.print()

    auditor = NetworkAuditor("intent.yml", verbose=True, mock_mode=True)
    
    # Override mock for leaf1 to simulate VLAN failure
    original_method = auditor._get_mock_live_state
    def mock_with_vlan_fail(hostname, scenario="pass"):
        if hostname == "leaf1":
            return original_method(hostname, scenario="fail_vlan")
        return original_method(hostname, scenario)
    
    auditor._get_mock_live_state = mock_with_vlan_fail
    report = auditor.run_audit()
    
    return report


def run_unreachable_scenario():
    """
    Run scenario where a switch is unreachable.
    
    This demonstrates handling of SSH connection failures.
    """
    console.print()
    console.print(Panel.fit(
        "[bold red]SCENARIO: Switch Unreachable[/bold red]\n"
        "[dim]Simulating SSH connection failure[/dim]",
        border_style="red"
    ))
    console.print()

    auditor = NetworkAuditor("intent.yml", verbose=True, mock_mode=True)
    
    # Override mock for leaf2 to simulate unreachable
    original_method = auditor._get_mock_live_state
    def mock_with_unreachable(hostname, scenario="pass"):
        if hostname == "leaf2":
            return original_method(hostname, scenario="unreachable")
        return original_method(hostname, scenario)
    
    auditor._get_mock_live_state = mock_with_unreachable
    report = auditor.run_audit()
    
    return report


def run_mixed_scenario():
    """
    Run scenario with mixed results.
    
    This demonstrates a realistic scenario with multiple issues.
    """
    console.print()
    console.print(Panel.fit(
        "[bold magenta]SCENARIO: Mixed Results[/bold magenta]\n"
        "[dim]Multiple issues detected across fabric[/dim]",
        border_style="magenta"
    ))
    console.print()

    auditor = NetworkAuditor("intent.yml", verbose=True, mock_mode=True)
    
    # Override mock for multiple failures
    original_method = auditor._get_mock_live_state
    def mock_mixed(hostname, scenario="pass"):
        if hostname == "spine1":
            return original_method(hostname, scenario="fail_bgp")
        elif hostname == "leaf2":
            return original_method(hostname, scenario="unreachable")
        return original_method(hostname, scenario)
    
    auditor._get_mock_live_state = mock_mixed
    report = auditor.run_audit()
    
    return report


def main():
    """Run demo scenarios based on command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Run demo scenarios for Automated Network Auditor"
    )
    parser.add_argument("--all", action="store_true", help="Run all scenarios")
    parser.add_argument("--pass", dest="run_pass", action="store_true", help="Run pass scenario")
    parser.add_argument("--fail-bgp", action="store_true", help="Run BGP failure scenario")
    parser.add_argument("--fail-vlan", action="store_true", help="Run VLAN failure scenario")
    parser.add_argument("--unreachable", action="store_true", help="Run unreachable scenario")
    parser.add_argument("--mixed", action="store_true", help="Run mixed results scenario")
    parser.add_argument("--save", action="store_true", help="Save output to files")
    
    args = parser.parse_args()
    
    # Default to all if no specific scenario selected
    if not any([args.all, args.run_pass, args.fail_bgp, args.fail_vlan, 
                args.unreachable, args.mixed]):
        args.all = True

    # Ensure output directories exist
    ensure_output_dirs()
    
    # Print header
    console.print()
    console.print(Panel.fit(
        "[bold cyan]╔══════════════════════════════════════════╗[/bold cyan]\n"
        "[bold cyan]║  Automated Network Auditor Demo Suite    ║[/bold cyan]\n"
        "[bold cyan]║  Network Production Engineering Demo     ║[/bold cyan]\n"
        "[bold cyan]╚══════════════════════════════════════════╝[/bold cyan]",
        border_style="cyan"
    ))
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    scenarios_run = []
    
    if args.all or args.run_pass:
        report = run_pass_scenario()
        scenarios_run.append(("pass", report))
        if args.save:
            # Move report to output folder
            os.rename("summary_report.md", f"output/reports/scenario_pass_{timestamp}.md")
    
    if args.all or args.fail_bgp:
        report = run_fail_bgp_scenario()
        scenarios_run.append(("fail_bgp", report))
        if args.save:
            os.rename("summary_report.md", f"output/reports/scenario_fail_bgp_{timestamp}.md")
    
    if args.all or args.fail_vlan:
        report = run_fail_vlan_scenario()
        scenarios_run.append(("fail_vlan", report))
        if args.save:
            os.rename("summary_report.md", f"output/reports/scenario_fail_vlan_{timestamp}.md")
    
    if args.all or args.unreachable:
        report = run_unreachable_scenario()
        scenarios_run.append(("unreachable", report))
        if args.save:
            os.rename("summary_report.md", f"output/reports/scenario_unreachable_{timestamp}.md")
    
    if args.all or args.mixed:
        report = run_mixed_scenario()
        scenarios_run.append(("mixed", report))
        if args.save:
            os.rename("summary_report.md", f"output/reports/scenario_mixed_{timestamp}.md")

    # Summary
    console.print()
    console.print(Panel.fit(
        "[bold]Demo Complete![/bold]\n\n"
        f"Scenarios run: {len(scenarios_run)}\n"
        f"Output saved to: output/reports/",
        title="Summary",
        border_style="green"
    ))
    
    if args.save:
        # Save console output as HTML
        console.save_html(f"output/screenshots/demo_output_{timestamp}.html")
        console.print(f"\n[dim]HTML output saved to: output/screenshots/demo_output_{timestamp}.html[/dim]")


if __name__ == "__main__":
    main()
