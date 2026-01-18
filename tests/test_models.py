"""
Unit tests for Pydantic data models.

Tests validate that the intent.yml schema is correctly enforced
and that data integrity is maintained.
"""

import pytest
from pydantic import ValidationError

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from models import (
    BGPNeighbor,
    BGPConfig,
    InterfaceConfig,
    VLANDefinition,
    SwitchConfig,
    NetworkIntent,
    AuditSettings,
    BGPAuditResult,
    VLANAuditResult,
    SwitchAuditResult,
)


class TestBGPNeighbor:
    """Tests for BGPNeighbor model."""

    def test_valid_neighbor(self):
        """Test creating a valid BGP neighbor."""
        neighbor = BGPNeighbor(
            neighbor_ip="10.0.1.1",
            remote_asn=65001,
            description="leaf1-eth1"
        )
        assert neighbor.neighbor_ip == "10.0.1.1"
        assert neighbor.remote_asn == 65001
        assert neighbor.description == "leaf1-eth1"

    def test_invalid_ip_address(self):
        """Test that invalid IP addresses are rejected."""
        with pytest.raises(ValidationError):
            BGPNeighbor(neighbor_ip="invalid.ip", remote_asn=65001)

    def test_invalid_ip_octets(self):
        """Test that IP with invalid octets is rejected."""
        with pytest.raises(ValidationError):
            BGPNeighbor(neighbor_ip="256.0.0.1", remote_asn=65001)

    def test_invalid_asn_too_low(self):
        """Test that ASN below 1 is rejected."""
        with pytest.raises(ValidationError):
            BGPNeighbor(neighbor_ip="10.0.1.1", remote_asn=0)

    def test_invalid_asn_too_high(self):
        """Test that ASN above 4294967295 is rejected."""
        with pytest.raises(ValidationError):
            BGPNeighbor(neighbor_ip="10.0.1.1", remote_asn=4294967296)

    def test_optional_description(self):
        """Test that description is optional."""
        neighbor = BGPNeighbor(neighbor_ip="10.0.1.1", remote_asn=65001)
        assert neighbor.description is None


class TestBGPConfig:
    """Tests for BGPConfig model."""

    def test_valid_bgp_config(self):
        """Test creating a valid BGP configuration."""
        config = BGPConfig(
            local_asn=65100,
            router_id="10.255.0.1",
            neighbors=[
                BGPNeighbor(neighbor_ip="10.0.1.1", remote_asn=65001),
                BGPNeighbor(neighbor_ip="10.0.2.1", remote_asn=65002),
            ]
        )
        assert config.local_asn == 65100
        assert len(config.neighbors) == 2

    def test_empty_neighbors_list(self):
        """Test that empty neighbors list is valid."""
        config = BGPConfig(
            local_asn=65100,
            router_id="10.255.0.1",
            neighbors=[]
        )
        assert len(config.neighbors) == 0


class TestSwitchConfig:
    """Tests for SwitchConfig model."""

    def test_valid_spine_config(self):
        """Test creating a valid spine switch configuration."""
        switch = SwitchConfig(
            hostname="spine1",
            role="spine",
            management_ip="172.20.20.11",
            platform="arista_eos",
            bgp=BGPConfig(
                local_asn=65100,
                router_id="10.255.0.1",
                neighbors=[]
            ),
            vlans=[]
        )
        assert switch.hostname == "spine1"
        assert switch.role == "spine"

    def test_valid_leaf_config(self):
        """Test creating a valid leaf switch configuration."""
        switch = SwitchConfig(
            hostname="leaf1",
            role="leaf",
            management_ip="172.20.20.21",
            platform="arista_eos",
            bgp=BGPConfig(
                local_asn=65001,
                router_id="10.255.1.1",
                neighbors=[]
            ),
            vlans=[10, 20, 30]
        )
        assert switch.role == "leaf"
        assert 10 in switch.vlans

    def test_invalid_role(self):
        """Test that invalid roles are rejected."""
        with pytest.raises(ValidationError):
            SwitchConfig(
                hostname="switch1",
                role="invalid_role",  # Must be 'spine' or 'leaf'
                management_ip="172.20.20.11",
                bgp=BGPConfig(local_asn=65100, router_id="10.255.0.1")
            )

    def test_invalid_vlan_id(self):
        """Test that invalid VLAN IDs are rejected."""
        with pytest.raises(ValidationError):
            SwitchConfig(
                hostname="leaf1",
                role="leaf",
                management_ip="172.20.20.21",
                bgp=BGPConfig(local_asn=65001, router_id="10.255.1.1"),
                vlans=[0, 10, 20]  # 0 is invalid
            )


class TestVLANDefinition:
    """Tests for VLANDefinition model."""

    def test_valid_vlan(self):
        """Test creating a valid VLAN definition."""
        vlan = VLANDefinition(id=10, name="MGMT", description="Management")
        assert vlan.id == 10
        assert vlan.name == "MGMT"

    def test_invalid_vlan_id_too_low(self):
        """Test that VLAN ID below 1 is rejected."""
        with pytest.raises(ValidationError):
            VLANDefinition(id=0, name="INVALID")

    def test_invalid_vlan_id_too_high(self):
        """Test that VLAN ID above 4094 is rejected."""
        with pytest.raises(ValidationError):
            VLANDefinition(id=4095, name="INVALID")


class TestAuditResults:
    """Tests for audit result models."""

    def test_bgp_audit_result_defaults(self):
        """Test BGPAuditResult default values."""
        result = BGPAuditResult()
        assert result.expected_neighbors == 0
        assert result.passed is False
        assert result.missing_neighbors == []

    def test_vlan_audit_result_defaults(self):
        """Test VLANAuditResult default values."""
        result = VLANAuditResult()
        assert result.expected_vlans == []
        assert result.passed is False

    def test_switch_audit_result(self):
        """Test SwitchAuditResult with all fields."""
        result = SwitchAuditResult(
            hostname="spine1",
            reachable=True,
            bgp_result=BGPAuditResult(passed=True, expected_neighbors=2, actual_neighbors=2),
            vlan_result=VLANAuditResult(passed=True),
            overall_passed=True
        )
        assert result.hostname == "spine1"
        assert result.overall_passed is True


class TestNetworkIntent:
    """Tests for NetworkIntent model."""

    def test_get_switch(self):
        """Test retrieving switch by hostname."""
        intent = NetworkIntent(
            network_name="Test Network",
            switches={
                "spine1": SwitchConfig(
                    hostname="spine1",
                    role="spine",
                    management_ip="172.20.20.11",
                    bgp=BGPConfig(local_asn=65100, router_id="10.255.0.1")
                )
            }
        )
        switch = intent.get_switch("spine1")
        assert switch is not None
        assert switch.hostname == "spine1"

    def test_get_nonexistent_switch(self):
        """Test retrieving non-existent switch returns None."""
        intent = NetworkIntent(
            network_name="Test Network",
            switches={}
        )
        assert intent.get_switch("nonexistent") is None

    def test_get_all_hostnames(self):
        """Test getting all switch hostnames."""
        intent = NetworkIntent(
            network_name="Test Network",
            switches={
                "spine1": SwitchConfig(
                    hostname="spine1", role="spine", management_ip="172.20.20.11",
                    bgp=BGPConfig(local_asn=65100, router_id="10.255.0.1")
                ),
                "leaf1": SwitchConfig(
                    hostname="leaf1", role="leaf", management_ip="172.20.20.21",
                    bgp=BGPConfig(local_asn=65001, router_id="10.255.1.1")
                ),
            }
        )
        hostnames = intent.get_all_hostnames()
        assert "spine1" in hostnames
        assert "leaf1" in hostnames

    def test_get_switches_by_role(self):
        """Test filtering switches by role."""
        intent = NetworkIntent(
            network_name="Test Network",
            switches={
                "spine1": SwitchConfig(
                    hostname="spine1", role="spine", management_ip="172.20.20.11",
                    bgp=BGPConfig(local_asn=65100, router_id="10.255.0.1")
                ),
                "spine2": SwitchConfig(
                    hostname="spine2", role="spine", management_ip="172.20.20.12",
                    bgp=BGPConfig(local_asn=65100, router_id="10.255.0.2")
                ),
                "leaf1": SwitchConfig(
                    hostname="leaf1", role="leaf", management_ip="172.20.20.21",
                    bgp=BGPConfig(local_asn=65001, router_id="10.255.1.1")
                ),
            }
        )
        spines = intent.get_switches_by_role("spine")
        assert len(spines) == 2
        leaves = intent.get_switches_by_role("leaf")
        assert len(leaves) == 1
