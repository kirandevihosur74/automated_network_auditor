"""
Pydantic Data Models for Automated Network Auditor (ANA)

This module defines the data schemas used to validate and parse the intent.yml
file (Source of Truth). Using Pydantic ensures data integrity and provides
clear error messages when the intent file is malformed.

Philosophy: Strong typing prevents runtime errors and makes the codebase
self-documenting for other engineers.
"""

from typing import Optional
from pydantic import BaseModel, Field, field_validator


class BGPNeighbor(BaseModel):
    """
    Represents a single BGP neighbor relationship.
    
    In a Leaf-Spine topology, each switch maintains eBGP sessions
    with its directly connected peers.
    
    Attributes:
        neighbor_ip: The IP address of the BGP peer
        remote_asn: The Autonomous System Number of the remote peer
        description: Human-readable description of the peering
    """
    neighbor_ip: str = Field(..., description="IP address of BGP neighbor")
    remote_asn: int = Field(..., ge=1, le=4294967295, description="Remote ASN (1-4294967295)")
    description: Optional[str] = Field(None, description="Description of the BGP session")

    @field_validator('neighbor_ip')
    @classmethod
    def validate_ip(cls, v: str) -> str:
        """Validate that the neighbor IP is a valid IPv4 address."""
        parts = v.split('.')
        if len(parts) != 4:
            raise ValueError(f"Invalid IPv4 address: {v}")
        for part in parts:
            if not part.isdigit() or not 0 <= int(part) <= 255:
                raise ValueError(f"Invalid IPv4 address: {v}")
        return v


class BGPConfig(BaseModel):
    """
    BGP configuration for a single switch.
    
    Attributes:
        local_asn: The local Autonomous System Number
        router_id: The BGP router-id (typically a loopback IP)
        neighbors: List of configured BGP neighbors
    """
    local_asn: int = Field(..., ge=1, le=4294967295, description="Local ASN")
    router_id: str = Field(..., description="BGP Router ID")
    neighbors: list[BGPNeighbor] = Field(default_factory=list, description="List of BGP neighbors")


class InterfaceConfig(BaseModel):
    """
    Network interface configuration.
    
    Attributes:
        name: Interface name (e.g., 'Ethernet1', 'Loopback0')
        description: Interface description
        ip_address: IP address with prefix length (e.g., '10.0.1.0/31')
        enabled: Administrative state of the interface
    """
    name: str = Field(..., description="Interface name")
    description: Optional[str] = Field(None, description="Interface description")
    ip_address: Optional[str] = Field(None, description="IP address with prefix")
    enabled: bool = Field(True, description="Administrative state")


class VLANDefinition(BaseModel):
    """
    Global VLAN definition with metadata.
    
    Attributes:
        id: VLAN ID (1-4094)
        name: VLAN name
        description: VLAN description
    """
    id: int = Field(..., ge=1, le=4094, description="VLAN ID")
    name: str = Field(..., description="VLAN name")
    description: Optional[str] = Field(None, description="VLAN description")


class SwitchConfig(BaseModel):
    """
    Complete configuration for a single network switch.
    
    This model represents the intended state of a switch including
    its identity, BGP configuration, interfaces, and VLANs.
    
    Attributes:
        hostname: Device hostname
        role: Device role ('spine' or 'leaf')
        management_ip: Management interface IP address
        platform: Network operating system (e.g., 'arista_eos')
        bgp: BGP configuration
        interfaces: List of interface configurations
        vlans: List of VLAN IDs that should exist on the switch
    """
    hostname: str = Field(..., description="Switch hostname")
    role: str = Field(..., pattern="^(spine|leaf)$", description="Switch role")
    management_ip: str = Field(..., description="Management IP address")
    platform: str = Field("arista_eos", description="Network OS platform")
    bgp: BGPConfig = Field(..., description="BGP configuration")
    interfaces: list[InterfaceConfig] = Field(default_factory=list, description="Interface configs")
    vlans: list[int] = Field(default_factory=list, description="List of VLAN IDs")

    @field_validator('vlans')
    @classmethod
    def validate_vlans(cls, v: list[int]) -> list[int]:
        """Ensure all VLAN IDs are valid (1-4094)."""
        for vlan_id in v:
            if not 1 <= vlan_id <= 4094:
                raise ValueError(f"Invalid VLAN ID: {vlan_id}. Must be 1-4094.")
        return v


class AuditSettings(BaseModel):
    """
    Settings for the audit process.
    
    Attributes:
        ssh_username: SSH username for device access
        ssh_password: SSH password for device access
        ssh_timeout: Connection timeout in seconds
        ssh_port: SSH port number
        strict_bgp_check: Fail audit if BGP neighbor count mismatches
        strict_vlan_check: Fail audit if VLANs are missing
        report_output: Path to output report file
    """
    ssh_username: str = Field("admin", description="SSH username")
    ssh_password: str = Field("admin", description="SSH password")
    ssh_timeout: int = Field(30, ge=1, le=300, description="SSH timeout in seconds")
    ssh_port: int = Field(22, ge=1, le=65535, description="SSH port")
    strict_bgp_check: bool = Field(True, description="Strict BGP neighbor checking")
    strict_vlan_check: bool = Field(True, description="Strict VLAN checking")
    report_output: str = Field("summary_report.md", description="Report output file")


class NetworkIntent(BaseModel):
    """
    Root model representing the complete network intent (Source of Truth).
    
    This is the top-level model that encompasses the entire intent.yml file.
    It defines the desired state of the network infrastructure that the
    auditor will compare against the live state.
    
    Attributes:
        network_name: Human-readable name for the network
        description: Description of the network purpose
        version: Intent file version for change tracking
        last_updated: Date of last modification
        global_vlans: List of globally defined VLANs
        switches: Dictionary of switch configurations keyed by hostname
        audit_settings: Configuration for the audit process
    
    Example:
        >>> import yaml
        >>> with open('intent.yml') as f:
        ...     data = yaml.safe_load(f)
        >>> intent = NetworkIntent(**data)
        >>> print(intent.switches['spine1'].bgp.local_asn)
        65100
    """
    network_name: str = Field(..., description="Network name")
    description: Optional[str] = Field(None, description="Network description")
    version: str = Field("1.0.0", description="Intent version")
    last_updated: Optional[str] = Field(None, description="Last update date")
    global_vlans: list[VLANDefinition] = Field(default_factory=list, description="Global VLAN definitions")
    switches: dict[str, SwitchConfig] = Field(..., description="Switch configurations")
    audit_settings: AuditSettings = Field(default_factory=AuditSettings, description="Audit settings")

    def get_switch(self, hostname: str) -> SwitchConfig | None:
        """
        Retrieve a switch configuration by hostname.
        
        Args:
            hostname: The hostname of the switch to retrieve
            
        Returns:
            SwitchConfig if found, None otherwise
        """
        return self.switches.get(hostname)

    def get_all_hostnames(self) -> list[str]:
        """
        Get a list of all switch hostnames in the intent.
        
        Returns:
            List of hostname strings
        """
        return list(self.switches.keys())

    def get_switches_by_role(self, role: str) -> dict[str, SwitchConfig]:
        """
        Filter switches by their role (spine/leaf).
        
        Args:
            role: The role to filter by ('spine' or 'leaf')
            
        Returns:
            Dictionary of matching switch configurations
        """
        return {
            hostname: config 
            for hostname, config in self.switches.items() 
            if config.role == role
        }


# ═══════════════════════════════════════════════════════════════════════════════
# Audit Result Models - Used by the auditor to track findings
# ═══════════════════════════════════════════════════════════════════════════════

class BGPAuditResult(BaseModel):
    """
    Result of BGP audit for a single switch.
    
    Attributes:
        expected_neighbors: Number of expected BGP neighbors
        actual_neighbors: Number of actual BGP neighbors found
        established_neighbors: Number of neighbors in Established state
        missing_neighbors: List of neighbor IPs that are missing
        extra_neighbors: List of unexpected neighbor IPs
        passed: Whether the BGP audit passed
        details: Additional details about the audit
    """
    expected_neighbors: int = Field(0, description="Expected neighbor count")
    actual_neighbors: int = Field(0, description="Actual neighbor count")
    established_neighbors: int = Field(0, description="Established neighbor count")
    missing_neighbors: list[str] = Field(default_factory=list, description="Missing neighbor IPs")
    extra_neighbors: list[str] = Field(default_factory=list, description="Extra neighbor IPs")
    passed: bool = Field(False, description="Audit pass/fail status")
    details: str = Field("", description="Audit details")


class VLANAuditResult(BaseModel):
    """
    Result of VLAN audit for a single switch.
    
    Attributes:
        expected_vlans: List of expected VLAN IDs
        actual_vlans: List of actual VLAN IDs found
        missing_vlans: List of VLANs that should exist but don't
        extra_vlans: List of VLANs that exist but shouldn't
        passed: Whether the VLAN audit passed
        details: Additional details about the audit
    """
    expected_vlans: list[int] = Field(default_factory=list, description="Expected VLANs")
    actual_vlans: list[int] = Field(default_factory=list, description="Actual VLANs")
    missing_vlans: list[int] = Field(default_factory=list, description="Missing VLANs")
    extra_vlans: list[int] = Field(default_factory=list, description="Extra VLANs")
    passed: bool = Field(False, description="Audit pass/fail status")
    details: str = Field("", description="Audit details")


class SwitchAuditResult(BaseModel):
    """
    Complete audit result for a single switch.
    
    Attributes:
        hostname: Switch hostname
        reachable: Whether the switch was reachable via SSH
        bgp_result: BGP audit results
        vlan_result: VLAN audit results
        overall_passed: Whether all audits passed
        error_message: Error message if switch was unreachable
    """
    hostname: str = Field(..., description="Switch hostname")
    reachable: bool = Field(False, description="SSH reachability status")
    bgp_result: BGPAuditResult = Field(default_factory=BGPAuditResult, description="BGP audit result")
    vlan_result: VLANAuditResult = Field(default_factory=VLANAuditResult, description="VLAN audit result")
    overall_passed: bool = Field(False, description="Overall audit status")
    error_message: Optional[str] = Field(None, description="Error message if unreachable")


class NetworkAuditReport(BaseModel):
    """
    Complete audit report for the entire network.
    
    Attributes:
        network_name: Name of the audited network
        audit_timestamp: When the audit was performed
        total_switches: Total number of switches audited
        switches_passed: Number of switches that passed all audits
        switches_failed: Number of switches that failed audits
        switches_unreachable: Number of unreachable switches
        results: Individual results for each switch
    """
    network_name: str = Field(..., description="Network name")
    audit_timestamp: str = Field(..., description="Audit timestamp")
    total_switches: int = Field(0, description="Total switch count")
    switches_passed: int = Field(0, description="Passed switch count")
    switches_failed: int = Field(0, description="Failed switch count")
    switches_unreachable: int = Field(0, description="Unreachable switch count")
    results: dict[str, SwitchAuditResult] = Field(default_factory=dict, description="Switch results")
