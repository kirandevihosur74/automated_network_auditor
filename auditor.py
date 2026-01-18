#!/usr/bin/env python3
"""
Automated Network Auditor (ANA) - Main Audit Engine

This module implements the core auditing logic for comparing live network
state against the intended state defined in intent.yml. It uses Scrapli
for SSH connectivity and Rich for beautiful CLI output.

Usage:
    python auditor.py [--intent intent.yml] [--verbose]

Philosophy:
    Intent-Based Networking treats the intent file as the single source
    of truth. Any deviation between intent and reality is a potential
    issue that needs attention.

Author: Network Production Engineering Demo
"""

import argparse
import json
import random
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table
from rich.text import Text

# Scrapli imports - optional for mock mode
try:
    from scrapli import Scrapli
    from scrapli.exceptions import ScrapliException
    SCRAPLI_AVAILABLE = True
except ImportError:
    SCRAPLI_AVAILABLE = False
    Scrapli = None
    ScrapliException = Exception

from models import (
    BGPAuditResult,
    NetworkAuditReport,
    NetworkIntent,
    SwitchAuditResult,
    SwitchConfig,
    VLANAuditResult,
)


# Initialize Rich console for beautiful output
console = Console()


class NetworkAuditor:
    """
    Main auditing engine for network infrastructure.
    
    This class orchestrates the entire audit process:
    1. Load and validate the intent file
    2. Connect to each switch and gather live state
    3. Compare live state against intended state
    4. Generate comprehensive reports
    
    Attributes:
        intent: Validated NetworkIntent object from intent.yml
        results: Dictionary of audit results per switch
        verbose: Enable verbose output for debugging
    
    Example:
        >>> auditor = NetworkAuditor('intent.yml')
        >>> auditor.run_audit()
        >>> auditor.generate_report()
    """

    def __init__(self, intent_file: str, verbose: bool = False, mock_mode: bool = False):
        """
        Initialize the NetworkAuditor with an intent file.
        
        Args:
            intent_file: Path to the intent.yml file
            verbose: Enable verbose debug output
            mock_mode: Use simulated switch responses instead of real SSH
            
        Raises:
            FileNotFoundError: If intent file doesn't exist
            ValidationError: If intent file fails Pydantic validation
        """
        self.intent_file = Path(intent_file)
        self.verbose = verbose
        self.mock_mode = mock_mode
        self.intent: NetworkIntent | None = None
        self.results: dict[str, SwitchAuditResult] = {}
        self._live_state: dict[str, dict[str, Any]] = {}
        
        self._load_intent()
        
        if self.mock_mode:
            console.print("[yellow]⚠ Running in MOCK MODE - using simulated switch responses[/yellow]")

    def _load_intent(self) -> None:
        """
        Load and validate the intent file using Pydantic models.
        
        This method reads the YAML file and validates it against
        the NetworkIntent Pydantic model, ensuring data integrity.
        
        Raises:
            FileNotFoundError: If the intent file doesn't exist
            yaml.YAMLError: If the YAML is malformed
            pydantic.ValidationError: If the data doesn't match the schema
        """
        if not self.intent_file.exists():
            raise FileNotFoundError(f"Intent file not found: {self.intent_file}")

        console.print(f"[cyan]Loading intent file:[/cyan] {self.intent_file}")
        
        with open(self.intent_file, 'r') as f:
            raw_data = yaml.safe_load(f)
        
        # Validate with Pydantic
        self.intent = NetworkIntent(**raw_data)
        
        console.print(
            f"[green]✓[/green] Loaded intent for [bold]{self.intent.network_name}[/bold] "
            f"with {len(self.intent.switches)} switches"
        )

    def _get_scrapli_connection(self, switch: SwitchConfig) -> Scrapli:
        """
        Create a Scrapli connection object for a switch.
        
        Args:
            switch: The switch configuration from intent
            
        Returns:
            Configured Scrapli connection object (not yet connected)
        """
        # Map platform to Scrapli driver
        platform_map = {
            "arista_eos": "arista_eos",
            "cisco_ios": "cisco_iosxe",
            "cisco_nxos": "cisco_nxos",
        }
        
        driver = platform_map.get(switch.platform, "arista_eos")
        settings = self.intent.audit_settings
        
        return Scrapli(
            host=switch.management_ip,
            auth_username=settings.ssh_username,
            auth_password=settings.ssh_password,
            auth_strict_key=False,
            platform=driver,
            port=settings.ssh_port,
            timeout_socket=settings.ssh_timeout,
            timeout_transport=settings.ssh_timeout,
            timeout_ops=settings.ssh_timeout,
        )

    def _get_mock_live_state(self, hostname: str, scenario: str = "pass") -> dict[str, Any]:
        """
        Generate simulated switch response for demo/testing purposes.
        
        This allows demonstrating the auditor without real network devices.
        
        Args:
            hostname: The hostname of the switch
            scenario: One of 'pass', 'fail_bgp', 'fail_vlan', 'unreachable'
            
        Returns:
            Simulated live state dictionary
        """
        switch = self.intent.get_switch(hostname)
        if not switch:
            return {
                "reachable": False,
                "error": f"Switch {hostname} not found in intent",
                "bgp_summary": {},
                "vlans": {},
            }

        # Simulate unreachable scenario for one switch randomly
        if scenario == "unreachable":
            return {
                "reachable": False,
                "error": "SSH connection failed: Connection timed out",
                "bgp_summary": {},
                "vlans": {},
            }

        # Build mock BGP data based on intent
        mock_bgp_peers = {}
        for neighbor in switch.bgp.neighbors:
            mock_bgp_peers[neighbor.neighbor_ip] = {
                "peerState": "Established",
                "asn": neighbor.remote_asn,
                "msgReceived": random.randint(1000, 5000),
                "msgSent": random.randint(1000, 5000),
                "prefixReceived": random.randint(1, 10),
            }

        # Simulate missing BGP neighbor for fail scenario
        if scenario == "fail_bgp" and mock_bgp_peers:
            # Remove one neighbor to simulate drift
            missing_peer = list(mock_bgp_peers.keys())[0]
            del mock_bgp_peers[missing_peer]
            if self.verbose:
                console.print(f"  [dim]Mock: Simulating missing BGP peer {missing_peer}[/dim]")

        # Build mock VLAN data based on intent
        mock_vlans = {}
        for vlan_id in switch.vlans:
            mock_vlans[str(vlan_id)] = {
                "name": f"VLAN{vlan_id}",
                "status": "active",
                "interfaces": [],
            }

        # Simulate missing VLAN for fail scenario
        if scenario == "fail_vlan" and mock_vlans:
            # Remove one VLAN to simulate drift
            missing_vlan = list(mock_vlans.keys())[0]
            del mock_vlans[missing_vlan]
            if self.verbose:
                console.print(f"  [dim]Mock: Simulating missing VLAN {missing_vlan}[/dim]")

        return {
            "reachable": True,
            "error": None,
            "bgp_summary": {"vrfs": {"default": {"peers": mock_bgp_peers}}},
            "vlans": {"vlans": mock_vlans},
        }

    def get_live_state(self, hostname: str) -> dict[str, Any]:
        """
        Connect to a switch and retrieve its live operational state.
        
        This method SSHs into the switch and runs structured commands
        to gather BGP and VLAN information in JSON format.
        
        In mock mode, returns simulated data for demonstration purposes.
        
        Args:
            hostname: The hostname of the switch to query
            
        Returns:
            Dictionary containing:
                - bgp_summary: Parsed BGP neighbor summary
                - vlans: Parsed VLAN information
                - reachable: Boolean indicating connectivity
                - error: Error message if connection failed
        
        Note:
            Uses Arista EOS JSON output format for structured data.
            Falls back to text parsing if JSON is unavailable.
        """
        # Use mock mode if enabled
        if self.mock_mode:
            if self.verbose:
                console.print(f"  [dim]Mock: Generating simulated data for {hostname}[/dim]")
            result = self._get_mock_live_state(hostname, scenario="pass")
            self._live_state[hostname] = result
            return result

        # Check if Scrapli is available for real connections
        if not SCRAPLI_AVAILABLE:
            console.print(f"[red]Error:[/red] Scrapli not installed. Use --mock for demo mode.")
            return {
                "reachable": False,
                "error": "Scrapli not installed - use --mock for demo mode",
                "bgp_summary": {},
                "vlans": {},
            }

        switch = self.intent.get_switch(hostname)
        if not switch:
            return {
                "reachable": False,
                "error": f"Switch {hostname} not found in intent",
                "bgp_summary": {},
                "vlans": {},
            }

        result = {
            "reachable": False,
            "error": None,
            "bgp_summary": {},
            "vlans": {},
        }

        try:
            conn = self._get_scrapli_connection(switch)
            
            if self.verbose:
                console.print(f"  [dim]Connecting to {switch.management_ip}...[/dim]")
            
            conn.open()
            
            # Get BGP summary in JSON format
            bgp_response = conn.send_command("show ip bgp summary | json")
            if bgp_response.failed:
                if self.verbose:
                    console.print(f"  [yellow]BGP command failed, trying without JSON[/yellow]")
                # Fallback: try text output
                bgp_response = conn.send_command("show ip bgp summary")
                result["bgp_summary"] = self._parse_bgp_text(bgp_response.result)
            else:
                try:
                    result["bgp_summary"] = json.loads(bgp_response.result)
                except json.JSONDecodeError:
                    result["bgp_summary"] = self._parse_bgp_text(bgp_response.result)

            # Get VLAN information in JSON format
            vlan_response = conn.send_command("show vlan | json")
            if vlan_response.failed:
                if self.verbose:
                    console.print(f"  [yellow]VLAN command failed, trying without JSON[/yellow]")
                vlan_response = conn.send_command("show vlan")
                result["vlans"] = self._parse_vlan_text(vlan_response.result)
            else:
                try:
                    result["vlans"] = json.loads(vlan_response.result)
                except json.JSONDecodeError:
                    result["vlans"] = self._parse_vlan_text(vlan_response.result)

            conn.close()
            result["reachable"] = True
            
        except ScrapliException as e:
            result["error"] = f"SSH connection failed: {str(e)}"
            if self.verbose:
                console.print(f"  [red]Connection error: {e}[/red]")
        except Exception as e:
            result["error"] = f"Unexpected error: {str(e)}"
            if self.verbose:
                console.print(f"  [red]Error: {e}[/red]")

        self._live_state[hostname] = result
        return result

    def _parse_bgp_text(self, output: str) -> dict[str, Any]:
        """
        Parse text-based BGP summary output as fallback.
        
        Args:
            output: Raw text output from 'show ip bgp summary'
            
        Returns:
            Dictionary with parsed BGP information
        """
        # Simple parser for BGP summary text output
        # This is a fallback when JSON output is unavailable
        neighbors = {}
        lines = output.strip().split('\n')
        
        for line in lines:
            parts = line.split()
            if len(parts) >= 9:
                # Try to identify neighbor lines (IP address first)
                try:
                    # Check if first part looks like an IP
                    if '.' in parts[0] and parts[0].count('.') == 3:
                        neighbor_ip = parts[0]
                        neighbors[neighbor_ip] = {
                            "peerState": parts[-1] if not parts[-1].isdigit() else "Established",
                            "asn": parts[2] if parts[2].isdigit() else "unknown",
                        }
                except (ValueError, IndexError):
                    continue
        
        return {"vrfs": {"default": {"peers": neighbors}}}

    def _parse_vlan_text(self, output: str) -> dict[str, Any]:
        """
        Parse text-based VLAN output as fallback.
        
        Args:
            output: Raw text output from 'show vlan'
            
        Returns:
            Dictionary with parsed VLAN information
        """
        vlans = {}
        lines = output.strip().split('\n')
        
        for line in lines:
            parts = line.split()
            if len(parts) >= 2:
                try:
                    vlan_id = int(parts[0])
                    if 1 <= vlan_id <= 4094:
                        vlans[str(vlan_id)] = {
                            "name": parts[1] if len(parts) > 1 else f"VLAN{vlan_id}",
                            "status": parts[2] if len(parts) > 2 else "active",
                        }
                except ValueError:
                    continue
        
        return {"vlans": vlans}

    def _audit_bgp(self, hostname: str, live_state: dict[str, Any]) -> BGPAuditResult:
        """
        Audit BGP configuration for a single switch.
        
        Compares the live BGP state against the intended configuration,
        checking for:
        - Correct number of neighbors
        - Missing neighbors
        - Extra (unexpected) neighbors
        - Neighbor establishment state
        
        Args:
            hostname: Switch hostname
            live_state: Live state data from get_live_state()
            
        Returns:
            BGPAuditResult with detailed findings
        """
        switch = self.intent.get_switch(hostname)
        result = BGPAuditResult()
        
        if not switch:
            result.details = f"Switch {hostname} not in intent"
            return result

        # Get expected neighbors from intent
        expected_neighbors = {n.neighbor_ip for n in switch.bgp.neighbors}
        result.expected_neighbors = len(expected_neighbors)

        # Parse live BGP state
        bgp_data = live_state.get("bgp_summary", {})
        
        # Handle Arista EOS JSON structure
        actual_neighbors = set()
        established_count = 0
        
        try:
            # Arista EOS structure: vrfs -> default -> peers
            vrfs = bgp_data.get("vrfs", {})
            default_vrf = vrfs.get("default", {})
            peers = default_vrf.get("peers", {})
            
            for peer_ip, peer_data in peers.items():
                actual_neighbors.add(peer_ip)
                state = peer_data.get("peerState", "")
                if state.lower() == "established":
                    established_count += 1
        except (AttributeError, TypeError):
            result.details = "Failed to parse BGP data"
            return result

        result.actual_neighbors = len(actual_neighbors)
        result.established_neighbors = established_count
        
        # Find missing and extra neighbors
        result.missing_neighbors = list(expected_neighbors - actual_neighbors)
        result.extra_neighbors = list(actual_neighbors - expected_neighbors)
        
        # Determine pass/fail
        strict = self.intent.audit_settings.strict_bgp_check
        
        if strict:
            # Strict mode: exact match required
            result.passed = (
                len(result.missing_neighbors) == 0 and
                result.expected_neighbors == result.actual_neighbors
            )
        else:
            # Lenient mode: just check if expected neighbors exist
            result.passed = len(result.missing_neighbors) == 0

        # Build details message
        if result.passed:
            result.details = f"All {result.expected_neighbors} BGP neighbors present"
            if result.established_neighbors < result.actual_neighbors:
                result.details += f" ({result.established_neighbors} established)"
        else:
            issues = []
            if result.missing_neighbors:
                issues.append(f"Missing: {', '.join(result.missing_neighbors)}")
            if result.extra_neighbors and strict:
                issues.append(f"Extra: {', '.join(result.extra_neighbors)}")
            result.details = "; ".join(issues)

        return result

    def _audit_vlans(self, hostname: str, live_state: dict[str, Any]) -> VLANAuditResult:
        """
        Audit VLAN configuration for a single switch.
        
        Compares the live VLAN state against the intended configuration,
        checking for:
        - Missing VLANs that should exist
        - Extra VLANs that shouldn't exist (in strict mode)
        
        Args:
            hostname: Switch hostname
            live_state: Live state data from get_live_state()
            
        Returns:
            VLANAuditResult with detailed findings
        """
        switch = self.intent.get_switch(hostname)
        result = VLANAuditResult()
        
        if not switch:
            result.details = f"Switch {hostname} not in intent"
            return result

        # Get expected VLANs from intent
        expected_vlans = set(switch.vlans)
        result.expected_vlans = list(expected_vlans)

        # If no VLANs expected (like on spines), auto-pass
        if not expected_vlans:
            result.passed = True
            result.details = "No VLANs required (spine role)"
            return result

        # Parse live VLAN state
        vlan_data = live_state.get("vlans", {})
        actual_vlans = set()
        
        try:
            # Handle Arista EOS JSON structure: vlans -> {vlan_id: {...}}
            vlans = vlan_data.get("vlans", {})
            for vlan_id_str in vlans.keys():
                try:
                    actual_vlans.add(int(vlan_id_str))
                except ValueError:
                    continue
        except (AttributeError, TypeError):
            result.details = "Failed to parse VLAN data"
            return result

        result.actual_vlans = list(actual_vlans)
        
        # Find missing and extra VLANs
        result.missing_vlans = list(expected_vlans - actual_vlans)
        result.extra_vlans = list(actual_vlans - expected_vlans - {1})  # Exclude default VLAN 1
        
        # Determine pass/fail
        strict = self.intent.audit_settings.strict_vlan_check
        
        if strict:
            result.passed = len(result.missing_vlans) == 0
        else:
            # Lenient: warn but don't fail for missing VLANs
            result.passed = True

        # Build details message
        if result.passed and not result.missing_vlans:
            result.details = f"All {len(expected_vlans)} VLANs present"
        else:
            issues = []
            if result.missing_vlans:
                issues.append(f"Missing VLANs: {result.missing_vlans}")
            if result.extra_vlans:
                issues.append(f"Extra VLANs: {result.extra_vlans}")
            result.details = "; ".join(issues) if issues else "VLANs OK"

        return result

    def audit(self) -> dict[str, SwitchAuditResult]:
        """
        Execute the full audit across all switches in the intent.
        
        This is the main orchestration method that:
        1. Iterates through all switches in the intent
        2. Gathers live state from each switch
        3. Compares against intended state
        4. Aggregates results
        
        Returns:
            Dictionary of SwitchAuditResult objects keyed by hostname
        """
        console.print()
        console.print(Panel.fit(
            f"[bold cyan]Auditing {self.intent.network_name}[/bold cyan]\n"
            f"[dim]{self.intent.description}[/dim]",
            border_style="cyan"
        ))
        console.print()

        hostnames = self.intent.get_all_hostnames()
        
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
        ) as progress:
            
            task = progress.add_task("[cyan]Auditing switches...", total=len(hostnames))
            
            for hostname in hostnames:
                progress.update(task, description=f"[cyan]Auditing {hostname}...")
                
                # Get live state
                live_state = self.get_live_state(hostname)
                
                # Create result object
                result = SwitchAuditResult(hostname=hostname)
                result.reachable = live_state.get("reachable", False)
                
                if not result.reachable:
                    result.error_message = live_state.get("error", "DOWN/UNREACHABLE")
                    result.overall_passed = False
                    result.bgp_result.details = "Switch unreachable"
                    result.vlan_result.details = "Switch unreachable"
                else:
                    # Run audits
                    result.bgp_result = self._audit_bgp(hostname, live_state)
                    result.vlan_result = self._audit_vlans(hostname, live_state)
                    result.overall_passed = result.bgp_result.passed and result.vlan_result.passed
                
                self.results[hostname] = result
                progress.advance(task)

        return self.results

    def generate_report(self) -> NetworkAuditReport:
        """
        Generate comprehensive audit report in console and Markdown format.
        
        This method:
        1. Displays a beautiful table in the terminal using Rich
        2. Writes a detailed Markdown report to the configured output file
        3. Returns a NetworkAuditReport object for programmatic access
        
        Returns:
            NetworkAuditReport containing all audit findings
        """
        timestamp = datetime.now().isoformat()
        
        # Calculate summary statistics
        total = len(self.results)
        passed = sum(1 for r in self.results.values() if r.overall_passed)
        failed = sum(1 for r in self.results.values() if r.reachable and not r.overall_passed)
        unreachable = sum(1 for r in self.results.values() if not r.reachable)

        report = NetworkAuditReport(
            network_name=self.intent.network_name,
            audit_timestamp=timestamp,
            total_switches=total,
            switches_passed=passed,
            switches_failed=failed,
            switches_unreachable=unreachable,
            results=self.results,
        )

        # Generate console output with Rich
        self._print_console_report(report)
        
        # Generate Markdown file
        self._write_markdown_report(report)
        
        return report

    def _print_console_report(self, report: NetworkAuditReport) -> None:
        """
        Print a beautiful console report using Rich library.
        
        Args:
            report: The NetworkAuditReport to display
        """
        console.print()
        
        # Summary panel
        if report.switches_unreachable > 0:
            status_color = "red"
            status_icon = "⚠"
        elif report.switches_failed > 0:
            status_color = "yellow"
            status_icon = "⚡"
        else:
            status_color = "green"
            status_icon = "✓"
        
        summary_text = (
            f"[bold]Network:[/bold] {report.network_name}\n"
            f"[bold]Timestamp:[/bold] {report.audit_timestamp}\n\n"
            f"[bold]Summary:[/bold]\n"
            f"  • Total Switches: {report.total_switches}\n"
            f"  • [green]Passed:[/green] {report.switches_passed}\n"
            f"  • [yellow]Failed:[/yellow] {report.switches_failed}\n"
            f"  • [red]Unreachable:[/red] {report.switches_unreachable}"
        )
        
        console.print(Panel(
            summary_text,
            title=f"[bold {status_color}]{status_icon} Audit Report[/bold {status_color}]",
            border_style=status_color,
        ))

        # Detailed results table
        table = Table(
            title="Switch Audit Results",
            show_header=True,
            header_style="bold cyan",
            border_style="dim",
        )
        
        table.add_column("Switch", style="bold")
        table.add_column("Status", justify="center")
        table.add_column("BGP", justify="center")
        table.add_column("VLANs", justify="center")
        table.add_column("Deviations", style="dim")

        for hostname, result in report.results.items():
            # Status column
            if not result.reachable:
                status = Text("DOWN", style="bold red")
            elif result.overall_passed:
                status = Text("PASS", style="bold green")
            else:
                status = Text("FAIL", style="bold yellow")

            # BGP column
            if not result.reachable:
                bgp_status = Text("N/A", style="dim")
            elif result.bgp_result.passed:
                bgp_status = Text("✓", style="green")
            else:
                bgp_status = Text("✗", style="red")

            # VLAN column
            if not result.reachable:
                vlan_status = Text("N/A", style="dim")
            elif result.vlan_result.passed:
                vlan_status = Text("✓", style="green")
            else:
                vlan_status = Text("✗", style="red")

            # Deviations column
            deviations = []
            if not result.reachable:
                deviations.append(result.error_message or "Unreachable")
            else:
                if not result.bgp_result.passed:
                    deviations.append(f"BGP: {result.bgp_result.details}")
                if not result.vlan_result.passed:
                    deviations.append(f"VLAN: {result.vlan_result.details}")
            
            deviation_text = "; ".join(deviations) if deviations else "None"

            table.add_row(hostname, status, bgp_status, vlan_status, deviation_text)

        console.print()
        console.print(table)
        console.print()

    def _write_markdown_report(self, report: NetworkAuditReport) -> None:
        """
        Write detailed Markdown report to file.
        
        Args:
            report: The NetworkAuditReport to write
        """
        output_path = Path(self.intent.audit_settings.report_output)
        
        md_lines = [
            f"# Network Audit Report",
            f"",
            f"**Network:** {report.network_name}",
            f"",
            f"**Audit Timestamp:** {report.audit_timestamp}",
            f"",
            f"---",
            f"",
            f"## Summary",
            f"",
            f"| Metric | Value |",
            f"|--------|-------|",
            f"| Total Switches | {report.total_switches} |",
            f"| ✅ Passed | {report.switches_passed} |",
            f"| ⚠️ Failed | {report.switches_failed} |",
            f"| ❌ Unreachable | {report.switches_unreachable} |",
            f"",
            f"---",
            f"",
            f"## Detailed Results",
            f"",
            f"| Switch | Status | BGP | VLANs | Deviations |",
            f"|--------|--------|-----|-------|------------|",
        ]

        for hostname, result in report.results.items():
            # Status
            if not result.reachable:
                status = "❌ DOWN"
            elif result.overall_passed:
                status = "✅ PASS"
            else:
                status = "⚠️ FAIL"

            # BGP
            if not result.reachable:
                bgp = "N/A"
            elif result.bgp_result.passed:
                bgp = "✅"
            else:
                bgp = "❌"

            # VLANs
            if not result.reachable:
                vlans = "N/A"
            elif result.vlan_result.passed:
                vlans = "✅"
            else:
                vlans = "❌"

            # Deviations
            deviations = []
            if not result.reachable:
                deviations.append(result.error_message or "Unreachable")
            else:
                if not result.bgp_result.passed:
                    deviations.append(f"BGP: {result.bgp_result.details}")
                if not result.vlan_result.passed:
                    deviations.append(f"VLAN: {result.vlan_result.details}")
            
            deviation_text = "; ".join(deviations) if deviations else "None"

            md_lines.append(f"| {hostname} | {status} | {bgp} | {vlans} | {deviation_text} |")

        # Add detailed section for each switch
        md_lines.extend([
            f"",
            f"---",
            f"",
            f"## Per-Switch Details",
            f"",
        ])

        for hostname, result in report.results.items():
            switch = self.intent.get_switch(hostname)
            md_lines.extend([
                f"### {hostname}",
                f"",
                f"- **Role:** {switch.role if switch else 'Unknown'}",
                f"- **Management IP:** {switch.management_ip if switch else 'Unknown'}",
                f"- **Reachable:** {'Yes' if result.reachable else 'No'}",
                f"",
            ])

            if result.reachable:
                md_lines.extend([
                    f"#### BGP Audit",
                    f"",
                    f"- **Status:** {'PASS' if result.bgp_result.passed else 'FAIL'}",
                    f"- **Expected Neighbors:** {result.bgp_result.expected_neighbors}",
                    f"- **Actual Neighbors:** {result.bgp_result.actual_neighbors}",
                    f"- **Established:** {result.bgp_result.established_neighbors}",
                ])
                if result.bgp_result.missing_neighbors:
                    md_lines.append(f"- **Missing:** {', '.join(result.bgp_result.missing_neighbors)}")
                if result.bgp_result.extra_neighbors:
                    md_lines.append(f"- **Extra:** {', '.join(result.bgp_result.extra_neighbors)}")
                md_lines.append(f"")

                md_lines.extend([
                    f"#### VLAN Audit",
                    f"",
                    f"- **Status:** {'PASS' if result.vlan_result.passed else 'FAIL'}",
                    f"- **Expected VLANs:** {result.vlan_result.expected_vlans}",
                    f"- **Actual VLANs:** {result.vlan_result.actual_vlans}",
                ])
                if result.vlan_result.missing_vlans:
                    md_lines.append(f"- **Missing:** {result.vlan_result.missing_vlans}")
                if result.vlan_result.extra_vlans:
                    md_lines.append(f"- **Extra:** {result.vlan_result.extra_vlans}")
                md_lines.append(f"")
            else:
                md_lines.extend([
                    f"**Error:** {result.error_message}",
                    f"",
                ])

        # Write file
        with open(output_path, 'w') as f:
            f.write('\n'.join(md_lines))
        
        console.print(f"[green]✓[/green] Report written to [bold]{output_path}[/bold]")

    def run_audit(self) -> NetworkAuditReport:
        """
        Execute the complete audit workflow.
        
        Convenience method that runs the full audit and generates the report.
        
        Returns:
            NetworkAuditReport containing all findings
        """
        self.audit()
        return self.generate_report()


def main():
    """
    Main entry point for the Automated Network Auditor.
    
    Parses command-line arguments and executes the audit.
    """
    parser = argparse.ArgumentParser(
        description="Automated Network Auditor (ANA) - Intent-Based Network Auditing",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python auditor.py                          # Use default intent.yml
  python auditor.py --intent custom.yml      # Use custom intent file
  python auditor.py --verbose                # Enable verbose output
  python auditor.py --mock                   # Demo mode with simulated switches

For more information, see README.md
        """
    )
    
    parser.add_argument(
        "--intent", "-i",
        default="intent.yml",
        help="Path to intent file (default: intent.yml)"
    )
    
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable verbose debug output"
    )
    
    parser.add_argument(
        "--mock", "-m",
        action="store_true",
        help="Run in mock mode with simulated switch responses (no real SSH)"
    )
    
    args = parser.parse_args()

    # Print banner
    console.print()
    console.print(Panel.fit(
        "[bold cyan]Automated Network Auditor (ANA)[/bold cyan]\n"
        "[dim]Intent-Based Network Compliance Checking[/dim]",
        border_style="cyan",
    ))

    try:
        auditor = NetworkAuditor(args.intent, verbose=args.verbose, mock_mode=args.mock)
        report = auditor.run_audit()
        
        # Exit code based on results
        if report.switches_unreachable > 0:
            sys.exit(2)  # Critical: switches unreachable
        elif report.switches_failed > 0:
            sys.exit(1)  # Warning: audit failures
        else:
            sys.exit(0)  # Success: all passed
            
    except FileNotFoundError as e:
        console.print(f"[red]Error:[/red] {e}")
        sys.exit(3)
    except Exception as e:
        console.print(f"[red]Error:[/red] {e}")
        if args.verbose:
            console.print_exception()
        sys.exit(3)


if __name__ == "__main__":
    main()
