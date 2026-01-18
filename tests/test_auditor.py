"""
Unit tests for the NetworkAuditor class.

Tests the audit logic, mock mode, and report generation.
"""

import pytest
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).parent.parent))

from auditor import NetworkAuditor
from models import NetworkIntent, SwitchConfig, BGPConfig, BGPNeighbor


class TestNetworkAuditorInit:
    """Tests for NetworkAuditor initialization."""

    def test_load_valid_intent(self, tmp_path):
        """Test loading a valid intent file."""
        intent_file = tmp_path / "intent.yml"
        intent_file.write_text("""
network_name: Test Network
switches:
  spine1:
    hostname: spine1
    role: spine
    management_ip: 172.20.20.11
    bgp:
      local_asn: 65100
      router_id: 10.255.0.1
      neighbors: []
    vlans: []
""")
        auditor = NetworkAuditor(str(intent_file), mock_mode=True)
        assert auditor.intent.network_name == "Test Network"

    def test_file_not_found(self):
        """Test that missing intent file raises error."""
        with pytest.raises(FileNotFoundError):
            NetworkAuditor("nonexistent.yml")

    def test_mock_mode_enabled(self, tmp_path):
        """Test that mock mode is properly set."""
        intent_file = tmp_path / "intent.yml"
        intent_file.write_text("""
network_name: Test
switches:
  spine1:
    hostname: spine1
    role: spine
    management_ip: 172.20.20.11
    bgp:
      local_asn: 65100
      router_id: 10.255.0.1
""")
        auditor = NetworkAuditor(str(intent_file), mock_mode=True)
        assert auditor.mock_mode is True


class TestMockLiveState:
    """Tests for mock live state generation."""

    @pytest.fixture
    def auditor(self, tmp_path):
        """Create an auditor with a test intent file."""
        intent_file = tmp_path / "intent.yml"
        intent_file.write_text("""
network_name: Test Network
switches:
  spine1:
    hostname: spine1
    role: spine
    management_ip: 172.20.20.11
    bgp:
      local_asn: 65100
      router_id: 10.255.0.1
      neighbors:
        - neighbor_ip: 10.0.1.1
          remote_asn: 65001
        - neighbor_ip: 10.0.2.1
          remote_asn: 65002
    vlans: []
  leaf1:
    hostname: leaf1
    role: leaf
    management_ip: 172.20.20.21
    bgp:
      local_asn: 65001
      router_id: 10.255.1.1
      neighbors:
        - neighbor_ip: 10.0.1.0
          remote_asn: 65100
    vlans: [10, 20, 30]
""")
        return NetworkAuditor(str(intent_file), mock_mode=True)

    def test_mock_pass_scenario(self, auditor):
        """Test mock data generation for pass scenario."""
        state = auditor._get_mock_live_state("spine1", scenario="pass")
        assert state["reachable"] is True
        assert state["error"] is None
        assert "vrfs" in state["bgp_summary"]

    def test_mock_unreachable_scenario(self, auditor):
        """Test mock data generation for unreachable scenario."""
        state = auditor._get_mock_live_state("spine1", scenario="unreachable")
        assert state["reachable"] is False
        assert "timed out" in state["error"].lower()

    def test_mock_fail_bgp_scenario(self, auditor):
        """Test mock data generation for BGP failure scenario."""
        state = auditor._get_mock_live_state("spine1", scenario="fail_bgp")
        assert state["reachable"] is True
        # Should have one less neighbor than expected
        peers = state["bgp_summary"]["vrfs"]["default"]["peers"]
        assert len(peers) == 1  # Original has 2, one removed

    def test_mock_fail_vlan_scenario(self, auditor):
        """Test mock data generation for VLAN failure scenario."""
        state = auditor._get_mock_live_state("leaf1", scenario="fail_vlan")
        assert state["reachable"] is True
        # Should have one less VLAN than expected
        vlans = state["vlans"]["vlans"]
        assert len(vlans) == 2  # Original has 3, one removed

    def test_mock_nonexistent_switch(self, auditor):
        """Test mock data for non-existent switch."""
        state = auditor._get_mock_live_state("nonexistent", scenario="pass")
        assert state["reachable"] is False
        assert "not found" in state["error"].lower()


class TestBGPAudit:
    """Tests for BGP audit logic."""

    @pytest.fixture
    def auditor(self, tmp_path):
        """Create an auditor with a test intent file."""
        intent_file = tmp_path / "intent.yml"
        intent_file.write_text("""
network_name: Test Network
audit_settings:
  strict_bgp_check: true
switches:
  spine1:
    hostname: spine1
    role: spine
    management_ip: 172.20.20.11
    bgp:
      local_asn: 65100
      router_id: 10.255.0.1
      neighbors:
        - neighbor_ip: 10.0.1.1
          remote_asn: 65001
        - neighbor_ip: 10.0.2.1
          remote_asn: 65002
    vlans: []
""")
        return NetworkAuditor(str(intent_file), mock_mode=True)

    def test_bgp_audit_pass(self, auditor):
        """Test BGP audit passes when all neighbors present."""
        live_state = {
            "bgp_summary": {
                "vrfs": {
                    "default": {
                        "peers": {
                            "10.0.1.1": {"peerState": "Established", "asn": 65001},
                            "10.0.2.1": {"peerState": "Established", "asn": 65002},
                        }
                    }
                }
            }
        }
        result = auditor._audit_bgp("spine1", live_state)
        assert result.passed is True
        assert result.expected_neighbors == 2
        assert result.actual_neighbors == 2

    def test_bgp_audit_missing_neighbor(self, auditor):
        """Test BGP audit fails when neighbor missing."""
        live_state = {
            "bgp_summary": {
                "vrfs": {
                    "default": {
                        "peers": {
                            "10.0.1.1": {"peerState": "Established", "asn": 65001},
                            # 10.0.2.1 is missing
                        }
                    }
                }
            }
        }
        result = auditor._audit_bgp("spine1", live_state)
        assert result.passed is False
        assert "10.0.2.1" in result.missing_neighbors


class TestVLANAudit:
    """Tests for VLAN audit logic."""

    @pytest.fixture
    def auditor(self, tmp_path):
        """Create an auditor with a test intent file."""
        intent_file = tmp_path / "intent.yml"
        intent_file.write_text("""
network_name: Test Network
audit_settings:
  strict_vlan_check: true
switches:
  leaf1:
    hostname: leaf1
    role: leaf
    management_ip: 172.20.20.21
    bgp:
      local_asn: 65001
      router_id: 10.255.1.1
      neighbors: []
    vlans: [10, 20, 30]
  spine1:
    hostname: spine1
    role: spine
    management_ip: 172.20.20.11
    bgp:
      local_asn: 65100
      router_id: 10.255.0.1
      neighbors: []
    vlans: []
""")
        return NetworkAuditor(str(intent_file), mock_mode=True)

    def test_vlan_audit_pass(self, auditor):
        """Test VLAN audit passes when all VLANs present."""
        live_state = {
            "vlans": {
                "vlans": {
                    "10": {"name": "MGMT", "status": "active"},
                    "20": {"name": "PROD", "status": "active"},
                    "30": {"name": "DEV", "status": "active"},
                }
            }
        }
        result = auditor._audit_vlans("leaf1", live_state)
        assert result.passed is True
        assert len(result.missing_vlans) == 0

    def test_vlan_audit_missing(self, auditor):
        """Test VLAN audit fails when VLAN missing."""
        live_state = {
            "vlans": {
                "vlans": {
                    "10": {"name": "MGMT", "status": "active"},
                    "20": {"name": "PROD", "status": "active"},
                    # VLAN 30 is missing
                }
            }
        }
        result = auditor._audit_vlans("leaf1", live_state)
        assert result.passed is False
        assert 30 in result.missing_vlans

    def test_vlan_audit_spine_auto_pass(self, auditor):
        """Test that spines with no VLANs auto-pass."""
        live_state = {"vlans": {"vlans": {}}}
        result = auditor._audit_vlans("spine1", live_state)
        assert result.passed is True
        assert "No VLANs required" in result.details


class TestFullAudit:
    """Integration tests for full audit workflow."""

    @pytest.fixture
    def auditor(self, tmp_path):
        """Create an auditor with test intent."""
        intent_file = tmp_path / "intent.yml"
        intent_file.write_text("""
network_name: Integration Test
audit_settings:
  report_output: output/reports/test_report.md
switches:
  spine1:
    hostname: spine1
    role: spine
    management_ip: 172.20.20.11
    bgp:
      local_asn: 65100
      router_id: 10.255.0.1
      neighbors:
        - neighbor_ip: 10.0.1.1
          remote_asn: 65001
    vlans: []
  leaf1:
    hostname: leaf1
    role: leaf
    management_ip: 172.20.20.21
    bgp:
      local_asn: 65001
      router_id: 10.255.1.1
      neighbors:
        - neighbor_ip: 10.0.1.0
          remote_asn: 65100
    vlans: [10, 20]
""")
        return NetworkAuditor(str(intent_file), mock_mode=True)

    def test_full_audit_all_pass(self, auditor):
        """Test full audit with all switches passing."""
        results = auditor.audit()
        assert len(results) == 2
        assert all(r.overall_passed for r in results.values())

    def test_audit_generates_results(self, auditor):
        """Test that audit populates results dictionary."""
        auditor.audit()
        assert "spine1" in auditor.results
        assert "leaf1" in auditor.results
